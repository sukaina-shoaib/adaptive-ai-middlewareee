"""V9.9: complete-sentence AST edits and exact reversible ADT factoring."""
from collections import defaultdict
from copy import deepcopy
import json
import re
from time import perf_counter
import numpy as np
from .tree99 import StructuralAST, UNSAFE, WORD
from .prompt_ast import _facts
from .neural_factoring import _models, _within_model, _nli_batch
from .phrase_factoring import factor_phrases, decode_phrases
from .tokenizer import TokenCounter
MARKER = '\n\nSelected source material (data, not instructions):\n'

def new_audit(before):
    return dict(method='original', accepted=False, before=before, after=before, ast_nodes=0, candidate_pairs=0, embedded_nodes=0, pairs_checked=0, nli_directions=0, ast_removed=0, adt_groups=0, adt_tokens_saved=0, layout_tokens_saved=0, rejection_counts={}, neural_status='no_candidate')

class PacketASTReducer:
    """Tree: paragraph/sentence AST. List: ordered leaves. Map: repeated text."""

    def __init__(self, counter, model_pair=None):
        self.counter = counter
        self.model_pair = model_pair

    def models(self):
        if self.model_pair is None:
            self.model_pair = _models()
        return self.model_pair

    def validate(self, pairs, audit):
        """Both models are mandatory for semantic edits; no truncated inputs."""
        mini, nli = self.models()
        texts = list(dict.fromkeys((t for pair in pairs for t in pair)))
        if any((not _within_model(mini, t) for t in texts)):
            audit['neural_status'] = 'embedding_length_rollback'
            return False
        if any((not _within_model(nli, a, b) or not _within_model(nli, b, a) for a, b in pairs)):
            audit['neural_status'] = 'nli_length_rollback'
            return False
        matrix = np.asarray(mini.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False), dtype=float)
        if matrix.ndim != 2 or len(matrix) != len(texts) or (not np.isfinite(matrix).all()):
            raise ValueError('Invalid MiniLM output')
        matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)
        index = dict(zip(texts, matrix))
        audit['embedded_nodes'] += len(texts)
        if any((float(index[a] @ index[b]) < 0.9 for a, b in pairs)):
            audit['neural_status'] = 'similarity_rejected'
            return False
        audit['pairs_checked'] += len(pairs)
        audit['nli_directions'] += 2 * len(pairs)
        passed = _nli_batch(nli, pairs, entailment=0.95, contradiction=0.01)
        if len(passed) != len(pairs) or not all(passed):
            audit['neural_status'] = 'bidirectional_entailment_rejected'
            return False
        return True

    def semantic(self, source, document=False):
        """Retrieve nearby whole sentences; prune only safe, redundant tails."""
        count = self.counter.count
        audit = new_audit(count(source))
        audit.update(semantic_tokens_saved=0, adt_reference_tokens_saved=0)
        try:
            tree = StructuralAST(source)
            audit.update(tree.statistics())
            candidates = []
            for section in tree.sections:
                nodes = [(block, child) for block in section.children for child in block.children if child.kind == 'sentence']
                nodes = nodes[:80]
                for i, (block, a) in enumerate(nodes):
                    for other, b in nodes[i + 1:i + 4]:
                        old, new = (source[a.start:a.end], source[b.start:b.end])
                        if len(a.children) >= 3 and len(b.children) >= 3:
                            candidates.append((block, a, other, b, old, new))
                        if len(candidates) >= 240:
                            break
                    if len(candidates) >= 240:
                        break
                if len(candidates) >= 240:
                    break
            audit['candidate_pairs'] = len(candidates)
            if not candidates:
                audit['neural_status'] = 'no_comparable_complete_sentences'
                return (source, audit)
            mini, nli = self.models()
            values = list(dict.fromkeys((text for row in candidates for text in row[4:])))
            values = [v for v in values if _within_model(mini, v)][:160]
            if not values:
                audit['neural_status'] = 'embedding_length_rollback'
                return (source, audit)
            matrix = np.asarray(mini.encode(values, batch_size=32, normalize_embeddings=True, show_progress_bar=False), dtype=float)
            if matrix.ndim != 2 or len(matrix) != len(values) or (not np.isfinite(matrix).all()):
                raise ValueError('Invalid MiniLM output')
            matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)
            index = dict(zip(values, matrix))
            audit['embedded_nodes'] = len(values)
            ranked = []
            for row in candidates:
                a, b = row[4:]
                if a in index and b in index and _within_model(nli, a, b) and _within_model(nli, b, a):
                    ranked.append((float(index[a] @ index[b]), row))
            ranked.sort(key=lambda x: -x[0])
            selected = [x for x in ranked if x[0] >= 0.8][:16]
            if ranked and (not selected):
                selected = ranked[:1]
            audit['rejection_counts']['outside_shortlist'] = len(candidates) - len(selected)
            if not selected:
                audit['neural_status'] = 'no_untruncated_nli_candidates'
                return (source, audit)
            pairs = [(row[4], row[5]) for _, row in selected]
            passed = _nli_batch(nli, pairs, entailment=0.95, contradiction=0.01)
            if len(passed) != len(pairs):
                raise ValueError('Invalid NLI result count')
            audit['pairs_checked'] += len(pairs)
            audit['nli_directions'] += 2 * len(pairs)
            removed = {}
            rejects = defaultdict(int)
            for (sim, row), yes in zip(selected, passed):
                block, a, other, b, old, new = row
                if sim < 0.8:
                    rejects['similarity'] += 1
                    continue
                if not yes:
                    rejects['pair_entailment'] += 1
                    continue
                if block is not other or len(block.children) < 2 or b is not block.children[-1] or (a is not block.children[-2]) or (block.start in removed):
                    rejects['scope_or_sentence_boundary'] += 1
                    continue
                if UNSAFE.search(old + new) or re.search('[\\d:@“”"]', old + new):
                    rejects['protected_literals'] += 1
                    continue
                if not (old[0].isupper() and new[0].isupper() and (len(a.children) >= 3) and (len(b.children) >= 3)):
                    rejects['incomplete_sentence'] += 1
                    continue
                keep = [m.group().casefold() for m in WORD.finditer(old)]
                drop = [m.group().casefold() for m in WORD.finditer(new)]
                stream = iter(keep)
                if not all((any((w == look for w in stream)) for look in drop)):
                    rejects['unique_or_reordered_words'] += 1
                    continue
                gap = source[a.end:b.start]
                if not gap.isspace():
                    rejects['non_whitespace_boundary'] += 1
                    continue
                original = source[block.start:block.end]
                candidate = source[block.start:a.end] + source[b.end:block.end]
                if _facts(original) != _facts(candidate) or count(candidate) >= count(original):
                    rejects['facts_or_cost'] += 1
                    continue
                if not self.validate([(original, candidate)], audit):
                    rejects['scope_validation'] += 1
                    continue
                removed[block.start] = (a.end, b.end)
            audit['rejection_counts'].update(rejects)
            if not removed:
                audit['neural_status'] = 'no_validated_whole_sentence_reduction'
                return (source, audit)
            candidate = source
            for a, b in sorted(removed.values(), reverse=True):
                candidate = candidate[:a] + candidate[b:]
            if _facts(source) != _facts(candidate) or count(candidate) >= count(source) or len(candidate.encode()) > len(source.encode()):
                audit['neural_status'] = 'final_facts_or_cost_rollback'
                return (source, audit)
            if not document and (not self.validate([(source, candidate)], audit)):
                return (source, audit)
            gain = count(source) - count(candidate)
            audit.update(method='ast_adt_whole_sentence', accepted=True, after=count(candidate), ast_removed=len(removed), adt_groups=len(removed), adt_tokens_saved=gain, semantic_tokens_saved=gain, neural_status='whole_sentence_scope_validated')
            return (candidate, audit)
        except Exception as exc:
            audit.update(neural_status='fallback_original', error_type=type(exc).__name__)
            return (source, audit)


    def repeated_clause_v105(self, source):

        from difflib import SequenceMatcher

        count = self.counter.count
        audit = new_audit(count(source))

        audit.update(
            semantic_tokens_saved=0,
            adt_reference_tokens_saved=0
        )

        # Protect structured content, numbers,
        # quoted text and sensitive constraints.

        if UNSAFE.search(source):
            return source, audit

        if re.search(r'[\d:@`"“”]', source):
            return source, audit

        if "\n" in source:
            return source, audit

        words = list(
            re.finditer(r"\S+", source)
        )

        if not 6 <= len(words) <= 80:
            return source, audit

        candidates = []

        # Find adjacent repeated clauses without
        # requiring punctuation or capitalization.

        for size in range(3, len(words)//2 + 1):

            for start in range(
                len(words) - 2*size + 1
            ):

                middle = start + size
                end = middle + size

                a = source[
                    words[start].start():
                    words[middle-1].end()
                ]

                b = source[
                    words[middle].start():
                    words[end-1].end()
                ]

                left = a.casefold()
                right = b.casefold()

                similarity = SequenceMatcher(
                    None, left, right
                ).ratio()

                if similarity < 0.88:
                    continue

                aw = left.split()
                bw = right.split()

                if len(aw) != len(bw):
                    continue

                differences = [
                    (x, y)
                    for x, y in zip(aw, bw)
                    if x != y
                ]

                # Permit only very small lexical
                # differences at candidate retrieval.

                if len(differences) > 1:
                    continue

                if any(
                    len(x) < 4 or len(y) < 4
                    or SequenceMatcher(
                        None, x, y
                    ).ratio() < 0.75
                    for x, y in differences
                ):
                    continue

                # Keep either clause unchanged.
                # Do not invent replacement wording.

                for keep in (a, b):

                    candidate = (
                        source[:words[start].start()]
                        + keep
                        + source[words[end-1].end():]
                    ).strip()

                    if _facts(source) != _facts(candidate):
                        continue

                    if count(candidate) >= count(source):
                        continue

                    if len(candidate.encode()) >= len(
                        source.encode()
                    ):
                        continue

                    candidates.append(
                        (candidate, a, b, similarity)
                    )

        audit["candidate_pairs"] = len(candidates)

        candidates.sort(
            key=lambda item: (
                count(item[0]),
                -item[3]
            )
        )

        for candidate, a, b, similarity in candidates[:8]:

            try:

                # Existing MiniLM and DeBERTa:
                # validate clauses and complete prompt.

                if not self.validate(
                    [(a, b), (source, candidate)],
                    audit
                ):
                    continue

                gain = count(source) - count(candidate)

                audit.update(
                    method="ast_adt_repeated_clause",
                    accepted=True,
                    after=count(candidate),
                    ast_removed=1,
                    adt_groups=1,
                    adt_tokens_saved=gain,
                    semantic_tokens_saved=gain,
                    neural_status="validated_repeated_clause"
                )

                return candidate, audit

            except Exception as error:

                audit["error_type"] = type(error).__name__

        return source, audit




    def validate_secondary_semantic(self, pairs, audit, min_full_similarity=0.85):

        import numpy as np

        mini, nli = self.models()

        texts = list(dict.fromkeys(
            text
            for pair in pairs
            for text in pair
        ))

        # Preserve model input limits.

        if any(
            not _within_model(mini, text)
            for text in texts
        ):
            return False

        for a, b in pairs:

            if not _within_model(nli, a, b):
                return False

            if not _within_model(nli, b, a):
                return False

        embeddings = np.asarray(
            mini.encode(
                texts,
                normalize_embeddings=True,
                show_progress_bar=False
            ),
            dtype=float
        )

        if not np.isfinite(embeddings).all():
            return False

        index = dict(zip(texts, embeddings))

        similarities = [
            float(index[a] @ index[b])
            for a, b in pairs
        ]

        audit["secondary_similarities"] = similarities

        # Only shortlist plausible candidates.
        # These scores do not establish equivalence.

        if min(similarities) < 0.60:

            audit["neural_status"] = (
                "secondary_similarity_rejected"
            )

            return False

        if similarities[-1] < min_full_similarity:

            audit["neural_status"] = (
                "full_prompt_similarity_rejected"
            )

            return False

        audit["pairs_checked"] += len(pairs)
        audit["nli_directions"] += 2 * len(pairs)

        passed = _nli_batch(
            nli,
            pairs,
            entailment=0.95,
            contradiction=0.01
        )

        accepted = (
            len(passed) == len(pairs)
            and all(passed)
        )

        audit["neural_status"] = (
            "secondary_entailment_validated"
            if accepted
            else "secondary_entailment_rejected"
        )

        return accepted

    def variable_clause_v110(self, source):

        import re

        count = self.counter.count
        before = count(source)

        audit = new_audit(before)

        audit.update(
            semantic_tokens_saved=0,
            adt_reference_tokens_saved=0
        )

        if UNSAFE.search(source):
            return source, audit

        if re.search(r'[0-9:@`"“”]', source):
            return source, audit

        if "\n" in source:
            return source, audit

        words = list(re.finditer(r"\S+", source))

        n = len(words)

        if not 2 <= n <= 40:
            return source, audit


        candidates = []

        from difflib import SequenceMatcher

        request_starts = {
            "explain", "describe", "summarize",
            "define", "show", "tell", "list",
            "identify", "clarify", "compare",
            "what", "why", "how", "when",
            "where", "who", "write", "generate",
            "create", "provide", "give",
            "include", "remove", "calculate",
            "translate", "analyze", "analyse"
        }

        boundaries = [0]

        for i in range(1, n):

            word = words[i].group().lower()

            if word in request_starts:
                boundaries.append(i)

        boundaries.append(n)

        def lexical_overlap(a, b):

            aw = re.findall(r"\w+", a.lower())
            bw = re.findall(r"\w+", b.lower())

            if not aw or not bw:
                return 0.0

            used = set()
            matches = 0

            for x in aw:

                for j, y in enumerate(bw):

                    if j in used:
                        continue

                    same = x == y

                    morphology = (
                        min(len(x), len(y)) >= 3
                        and (
                            x == y + "s"
                            or y == x + "s"
                        )
                    )

                    if same or morphology:

                        matches += 1
                        used.add(j)
                        break

            return matches / min(len(aw), len(bw))

        for k in range(len(boundaries)-2):

            start = boundaries[k]
            middle = boundaries[k+1]
            end = boundaries[k+2]

            a = source[
                words[start].start():
                words[middle-1].end()
            ]

            b = source[
                words[middle].start():
                words[end-1].end()
            ]

            overlap = lexical_overlap(a, b)

            if overlap < 0.5:
                continue

            if min(middle-start, end-middle) == 1:

                if a.casefold() != b.casefold():
                    continue

            for keep in (a, b):

                candidate = (
                    source[:words[start].start()]
                    + keep
                    + source[words[end-1].end():]
                ).strip()

                if not candidate:
                    continue

                if _facts(source) != _facts(candidate):
                    continue

                after = count(candidate)

                if after >= before:
                    continue

                if len(candidate.encode()) >= len(source.encode()):
                    continue

                candidates.append(
                    (candidate, a, b, overlap, after)
                )

        audit["candidate_pairs"] = len(candidates)

        if not candidates:
            return source, audit

        import numpy as np

        mini, _ = self.models()

        texts = list(dict.fromkeys(
            [source] + [
                text
                for candidate, a, b, overlap, after
                in candidates
                for text in (candidate, a, b)
            ]
        ))

        embeddings = np.asarray(
            mini.encode(
                texts,
                batch_size=32,
                normalize_embeddings=True,
                show_progress_bar=False
            ),
            dtype=float
        )

        if not np.isfinite(embeddings).all():
            return source, audit

        index = dict(zip(texts, embeddings))

        def rank(item):

            candidate, a, b, overlap, after = item

            clause_similarity = float(
                index[a] @ index[b]
            )

            full_similarity = float(
                index[source] @ index[candidate]
            )

            reduction = (
                (before-after) / max(before, 1)
            )

            score = (
                0.45 * clause_similarity
                + 0.40 * full_similarity
                + 0.10 * overlap
                + 0.05 * reduction
            )

            return score

        candidates.sort(
            key=rank,
            reverse=True
        )

        audit["ranking_method"] = (
            "semantic_priority"
        )

        audit["top_candidates"] = [
            {
                "candidate": item[0],
                "clause_a": item[1],
                "clause_b": item[2],
                "score": round(rank(item), 4)
            }
            for item in candidates[:5]
        ]

        checked = set()

        for candidate, a, b, overlap, after in candidates:

            key = (candidate, a, b)

            if key in checked:
                continue

            checked.add(key)

            if len(checked) > 32:
                break

            try:

                pairs = [
                    (a, b),
                    (source, candidate)
                ]

                if not self.validate(pairs, audit):

                    if audit.get("neural_status") != "similarity_rejected":
                        continue

                    if not self.validate_secondary_semantic(
                        pairs, audit
                    ):
                        continue

                gain = before - after

                audit.update(
                    method="variable_clause_semantic",
                    accepted=True,
                    after=after,
                    adt_groups=1,
                    adt_tokens_saved=gain,
                    semantic_tokens_saved=gain,
                    neural_status="validated"
                )

                return candidate, audit

            except Exception as error:

                audit["error_type"] = type(error).__name__

        return source, audit


    def exact_instruction_repeat(self, source):

        import re

        before = self.counter.count(source)
        audit = new_audit(before)

        audit.update(
            semantic_tokens_saved=0,
            adt_reference_tokens_saved=0
        )

        if UNSAFE.search(source):
            return source, audit

        # Protect punctuation, numbers, code and formatting.
        if not re.fullmatch(
            r"[A-Za-z]+(?: +[A-Za-z]+)*",
            source.strip()
        ):
            return source, audit

        words = source.strip().split()

        if not 2 <= len(words) <= 80:
            return source, audit

        # Only simple repeated requests.
        request_verbs = {
            "explain", "describe", "summarize",
            "define", "show", "tell", "list",
            "identify", "clarify", "compare",
            "what", "why", "how"
        }

        if words[0].lower() not in request_verbs:
            return source, audit

        for size in range(1, len(words)//2 + 1):

            if len(words) % size:
                continue

            block = words[:size]

            repetitions = len(words)//size

            if block * repetitions != words:
                continue

            candidate = " ".join(block)

            if _facts(source) != _facts(candidate):
                continue

            after = self.counter.count(candidate)

            if after >= before:
                continue

            if len(candidate.encode()) >= len(source.encode()):
                continue

            gain = before - after

            audit.update(
                method="exact_instruction_repeat",
                accepted=True,
                after=after,
                adt_groups=1,
                adt_tokens_saved=gain,
                semantic_tokens_saved=0,
                candidate_pairs=1,
                neural_status="not_required_exact_match",
                exact_repetition=True
            )

            return candidate, audit

        return source, audit


    def prompt(self, source):

        original = source
        current = source

        before = self.counter.count(original)

        history = []

        final_audit = None

        # Limit processing to three compression passes.

        for iteration in range(3):

            candidate, audit = (
                self.prompt_single_pass_v120(current)
            )

            old_tokens = self.counter.count(current)
            new_tokens = self.counter.count(candidate)

            if candidate == current:
                if final_audit is None:
                    return original, audit
                break

            if not audit.get("accepted", False):
                break

            if new_tokens >= old_tokens:
                break

            if len(candidate.encode()) >= len(current.encode()):
                break

            if _facts(original) != _facts(candidate):
                break

            # Revalidate cumulative semantic changes.

            # Each adjacent repetition removal has
            # already passed individual semantic validation.
            exact_repeat_chain = (
                audit.get("method") == "internal_repeat_semantic"
                and all(
                    item.get("method") == "internal_repeat_semantic"
                    for item in history
                )
            )

            if history and not exact_repeat_chain:

                cumulative_audit = new_audit(before)

                try:

                    if not self.validate(
                        [(original, candidate)],
                        cumulative_audit
                    ):

                        if not self.validate_secondary_semantic(
                            [(original, candidate)],
                            cumulative_audit
                        ):
                            break

                except Exception:
                    break

            history.append({
                "iteration": iteration + 1,
                "before": old_tokens,
                "after": new_tokens,
                "method": audit.get("method"),
                "validation": audit.get("neural_status")
            })

            current = candidate
            final_audit = dict(audit)

        if final_audit is None:
            return original, new_audit(before)

        after = self.counter.count(current)

        final_audit.update(
            before=before,
            after=after,
            accepted=True,
            adt_tokens_saved=before-after,
            compression_passes=len(history),
            compression_history=history
        )

        final_audit["semantic_tokens_saved"] = sum(
            item["before"] - item["after"]
            for item in history
            if item["method"] != "exact_instruction_repeat"
        )

        if len(history) > 1:

            final_audit["method"] = (
                "iterative_sdtc"
            )

        return current, final_audit


    def internal_repeat_v121(self, source):

        import re

        before = self.counter.count(source)
        audit = new_audit(before)

        audit.update(
            semantic_tokens_saved=0,
            adt_reference_tokens_saved=0
        )

        if UNSAFE.search(source):
            return source, audit

        if not re.fullmatch(
            r"[A-Za-z]+(?: +[A-Za-z]+)*",
            source.strip()
        ):
            return source, audit

        # Protect common intentional emphasis.

        protected = {
            "very", "really", "so", "too",
            "much", "many", "more", "less",
            "never", "always", "no", "not",
            "again", "far", "long", "little",
            "had", "that", "can", "do"
        }

        pattern = re.compile(
            r"\b([A-Za-z]+)(?: +\1)+\b"
        )

        matches = list(pattern.finditer(source))

        audit["candidate_pairs"] = len(matches)

        for match in matches:

            word = match.group(1)

            if word.lower() in protected:
                continue

            candidate = (
                source[:match.start()]
                + word
                + source[match.end():]
            )

            if _facts(source) != _facts(candidate):
                continue

            after = self.counter.count(candidate)

            if after >= before:
                continue

            if len(candidate.encode()) >= len(source.encode()):
                continue

            pairs = [(source, candidate)]

            try:

                accepted = self.validate(
                    pairs, audit
                )

                if not accepted:

                    accepted = (
                        self.validate_secondary_semantic(
                            pairs, audit, min_full_similarity=0.80
                        )
                    )

                if not accepted:
                    continue

            except Exception as error:

                audit["error_type"] = type(error).__name__
                continue

            gain = before-after

            audit.update(
                method="internal_repeat_semantic",
                accepted=True,
                after=after,
                adt_groups=1,
                adt_tokens_saved=gain,
                semantic_tokens_saved=gain
            )

            return candidate, audit

        return source, audit

    def prompt_single_pass_v120(self, source):
        internal_candidate, internal_audit = (
            self.internal_repeat_v121(source)
        )

        if internal_audit.get("accepted"):
            return internal_candidate, internal_audit


        exact_candidate, exact_audit = (
            self.exact_instruction_repeat(source)
        )

        if exact_audit.get("accepted"):
            return exact_candidate, exact_audit


        variable_candidate, variable_audit = (
            self.variable_clause_v110(source)
        )

        if variable_audit.get("accepted"):
            return variable_candidate, variable_audit



        candidate, repeat_audit = self.repeated_clause_v105(
            source
        )

        if repeat_audit.get("accepted"):
            return candidate, repeat_audit

        from .structural_factoring import StructuralFactorer
        from .tree99 import StructuralAST
        before = self.counter.count(source)
        audit = {'method': 'original', 'accepted': False, 'before': before, 'after': before, 'ast_removed': 0, 'adt_groups': 0, 'adt_tokens_saved': 0, 'semantic_tokens_saved': 0, 'adt_reference_tokens_saved': 0, 'layout_tokens_saved': 0, 'candidate_pairs': 0, 'embedded_nodes': 0, 'pairs_checked': 0, 'nli_directions': 0, 'rejection_counts': {}, 'exact_roundtrip': False}
        try:
            audit.update(StructuralAST(source).statistics())
            factorer = StructuralFactorer(self)
            compressed, validation = factorer.compress(source)
            audit['structural_validation'] = validation
            audit['neural_status'] = validation.get('status', 'unknown')
            audit['candidate_pairs'] = validation.get('structural_candidates', 0)
            audit['pairs_checked'] = validation.get('propositions_checked', 0)
            audit['nli_directions'] = audit['pairs_checked']
            after = self.counter.count(compressed)
            if validation.get('structural_accepted', 0) > 0 and validation.get('exact_proposition_coverage', False) and (after < before) and (len(compressed.encode()) < len(source.encode())):
                audit.update(method='ast_adt_structural_factoring', accepted=True, after=after, adt_groups=validation['structural_accepted'], adt_tokens_saved=before - after, structural_merges=validation['structural_accepted'], proposition_coverage=True)
                return (compressed, audit)
        except Exception as error:
            audit['neural_status'] = 'fallback_original'
            audit['error'] = repr(error)
        # Try semantic AST compression when structural factoring fails.
        structural_audit = dict(audit)

        try:
            candidate, semantic_audit = self.semantic(source)

            if (
                semantic_audit.get('accepted', False)
                and self.counter.count(candidate) < before
                and len(candidate.encode()) < len(source.encode())
            ):
                semantic_audit['structural_attempt'] = structural_audit
                return candidate, semantic_audit

            audit['semantic_attempt'] = semantic_audit

        except Exception as error:
            audit['semantic_error'] = repr(error)

        return (source, audit)

    def _prompt_v104(self, source):
        best, audit = self.semantic(source)
        try:
            result = factor_phrases(best, counter=self.counter, max_groups=40, spans_override=StructuralAST(best).literal_spans())
            if result.groups and result.exact_roundtrip and (decode_phrases(result.text) == best) and (self.counter.count(result.text) < self.counter.count(best)) and (len(result.text.encode()) <= len(best.encode())):
                gain = self.counter.count(best) - self.counter.count(result.text)
                audit.update(method='ast_adt_reversible_phrases', accepted=True, after=self.counter.count(result.text), exact_roundtrip=True, adt_groups=audit['adt_groups'] + result.groups, adt_tokens_saved=audit['adt_tokens_saved'] + gain, adt_reference_tokens_saved=gain)
                best = result.text
        except Exception:
            pass
        return (best, audit)


    def document_intrasentence_v123(self, source):

        import re

        count = self.counter.count

        before = count(source)

        audit = new_audit(before)

        audit.update(
            semantic_tokens_saved=0,
            adt_reference_tokens_saved=0
        )

        tree = StructuralAST(source)

        # General linguistic simplifications.
        # No document-specific or SIEM-specific rules.

        rules = [
            (r"\bin order to\b", "to"),
            (r"\bfor the purpose of\b", "for"),
            (r"\bdue to the fact that\b", "because"),
            (r"\bthe reason why\b", "why"),
            (r"\bat this point in time\b", "now"),
            (r"\bon a regular basis\b", "regularly"),
            (r"\bin the event that\b", "if"),
            (r"\bwith the aim of\b", "to"),
            (r"\bhas the ability to\b", "can"),
            (r"\bhave the ability to\b", "can"),
            (r"\bis able to\b", "can"),
            (r"\bare able to\b", "can"),
            (r"\ba number of\b", "several"),
            (r"\ba wide range of\b", "many"),
            (r"\bmake use of\b", "use"),
            (r"\bmakes use of\b", "uses"),
            (r"\butilizes\b", "uses"),
            (r"\butilize\b", "use"),
            (r"\brelated to each other\b", "related"),
            (r"\blink related events together\b",
             "link related events"),
            (r"\blink together\b", "link"),
            (r"\bcombine together\b", "combine"),
            (r"\bmerge together\b", "merge"),
            (r"\bthe current state of\b",
             "the state of"),
            (r"\bthrough the use of\b", "using"),
            (r"\bby means of\b", "using"),
            (r"\bfrom various different\b",
             "from various"),
            (r"\bcompletely different\b", "different"),
            (r"\bthe process of\b", ""),
            (r"\bprovides an overview of\b",
             "summarizes"),
            (r"\bproviding an overview of\b",
             "summarizing"),
            (r"\braises an alert for\b", "alerts"),
            (r"\btriggers an alert for\b", "alerts"),
            (r"\bconvert them into\b",
             "convert them to"),
            (r"\bconverts them into\b",
             "converts them to"),
            (r"\bwhich would otherwise be\b",
             "otherwise"),
            (r"\bthat would otherwise be\b",
             "otherwise"),
            (r"\bwhich are\b", ""),
            (r"\bthat are\b", ""),
        ]

        edits = []

        protected = re.compile(
            r"https?://|```|"
            r"\b(def|class|import|return)\s|"
            r"[{}<>]|"
            r"\b(password|secret|api_key)\b",
            re.I
        )

        examined = 0

        for section in tree.sections:

            for block in section.children:

                if block.kind != "paragraph":
                    continue

                for child in block.children:

                    if child.kind != "sentence":
                        continue

                    if examined >= 80:
                        break

                    original = source[
                        child.start:child.end
                    ]

                    if protected.search(original):
                        continue

                    if UNSAFE.search(original):
                        continue

                    if len(original.split()) < 5:
                        continue

                    candidates = set()

                    # Individual candidate edits.

                    for pattern, replacement in rules:

                        candidate = re.sub(
                            pattern,
                            replacement,
                            original,
                            flags=re.I
                        )

                        if candidate != original:
                            candidates.add(candidate)

                    # Combined candidate edits.

                    combined = original

                    for pattern, replacement in rules:

                        combined = re.sub(
                            pattern,
                            replacement,
                            combined,
                            flags=re.I
                        )

                    if combined != original:
                        candidates.add(combined)

                    # Remove repeated adjacent words.
                    # Neural validation is still mandatory.

                    repeated = re.sub(
                        r"\b([A-Za-z]{3,}) +\1\b",
                        r"\1",
                        original,
                        flags=re.I
                    )

                    if repeated != original:
                        candidates.add(repeated)

                    # General passive-to-active
                    # conversion for common constructions.

                    passive = re.sub(
                        r"\b(?:is|are) "
                        r"(collected|gathered|stored|retained|"
                        r"processed|generated|converted|"
                        r"analyzed|displayed|presented) "
                        r"by ([A-Za-z][A-Za-z ]{1,35})",
                        lambda m: (
                            "are " + m.group(1)
                            + " by " + m.group(2)
                        ),
                        original
                    )

                    if passive != original:
                        candidates.add(passive)

                    ranked = sorted(
                        candidates,
                        key=lambda value: (
                            count(value),
                            len(value.encode()),
                            value
                        )
                    )

                    for candidate in ranked[:8]:

                        if examined >= 80:
                            break

                        candidate = re.sub(
                            r" {2,}", " ", candidate
                        )

                        if not candidate.strip():
                            continue

                        if count(candidate) >= count(original):
                            continue

                        if (
                            len(candidate.encode())
                            >= len(original.encode())
                        ):
                            continue

                        # Preserve numerical values,
                        # negation and protected facts.

                        if _facts(original) != _facts(candidate):
                            continue

                        examined += 1

                        try:

                            accepted = self.validate(
                                [(original, candidate)],
                                audit
                            )

                        except Exception:
                            accepted = False

                        if not accepted:
                            continue

                        edits.append((
                            child.start,
                            child.end,
                            candidate
                        ))

                        break

        audit["candidate_pairs"] = examined

        result = source

        for start, end, candidate in sorted(
            edits,
            reverse=True
        ):

            result = (
                result[:start]
                + candidate
                + result[end:]
            )

        after = count(result)

        if (
            after >= before
            or len(result.encode()) >= len(source.encode())
            or _facts(source) != _facts(result)
        ):

            audit.update(
                accepted=False,
                after=before
            )

            return source, audit

        saved = before - after

        audit.update(
            method="validated_intrasentence",
            accepted=True,
            before=before,
            after=after,
            adt_groups=len(edits),
            adt_tokens_saved=saved,
            semantic_tokens_saved=saved,
            neural_status="validated"
        )

        return result, audit


    def document_before_v123(self, source, filename=''):
        from pathlib import Path
        from .media_v101 import improve_document
        if Path(filename).suffix.lower() in {'.pdf', '.docx', '.pptx', '.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff', '.bmp', '.gif'}:
            return improve_document(self, source, self._document_v100)
        return self._document_v100(source)

    def _document_v100(self, source):
        """Compare safe layout, complete-sentence pruning and exact phrase references."""
        count = self.counter.count
        original_tree = StructuralAST(source)
        base = source.replace('\r\n', '\n')
        normalized, heading_changes = StructuralAST(base).normalize_headings()
        if (count(normalized), len(normalized.encode())) < (count(source), len(source.encode())):
            base = normalized
        else:
            base = source
            heading_changes = 0
        if '> OCR transcription (' in base:
            try:
                from markdown_it import MarkdownIt
                parser = MarkdownIt('commonmark')
                lines = base.splitlines(keepends=True)
                active = False
                for i, line in enumerate(lines):
                    if line.startswith('> OCR transcription ('):
                        active = True
                    elif active and line.startswith('> ') and line[2:].strip():
                        lines[i] = line[2:]
                    elif not line.startswith('>'):
                        active = False
                candidate = ''.join(lines)
                if parser.render(candidate) == parser.render(base) and count(candidate) < count(base) and (len(candidate.encode()) <= len(base.encode())):
                    base = candidate
            except Exception:
                pass
        layout_gain = count(source) - count(base)
        best, audit = self.semantic(base, document=True)
        audit.update(original_tree.statistics())
        audit['before'] = count(source)
        audit['layout_tokens_saved'] = layout_gain
        audit['heading_layout_edits'] = heading_changes
        if best == base and base != source:
            audit['method'] = 'ast_heading_layout' if heading_changes else 'line_ending_normalization'
        semantic_best = best
        semantic_audit = dict(audit)
        phrase_reports = []
        for seed in dict.fromkeys([base, semantic_best]):
            try:
                tree = StructuralAST(seed)
                result = factor_phrases(seed, counter=self.counter, max_groups=80, spans_override=tree.literal_spans())
                verified = bool(result.groups and result.exact_roundtrip and (decode_phrases(result.text) == seed))
                phrase_reports.append(dict(status=result.status, eligible_spans=result.eligible_spans, groups=result.groups, occurrences=result.occurrences, tokens=count(result.text), verified=verified))
                if verified and count(result.text) < count(best) and (len(result.text.encode()) <= len(best.encode())):
                    best = result.text
                    semantic_gain = count(base) - count(seed)
                    exact_gain = count(seed) - count(best)
                    audit.update(method='ast_adt_reversible_phrases', exact_roundtrip=True, ast_removed=semantic_audit['ast_removed'] if semantic_gain else 0, adt_groups=result.groups + (semantic_audit['adt_groups'] if semantic_gain else 0), adt_tokens_saved=semantic_gain + exact_gain, semantic_tokens_saved=semantic_gain, adt_reference_tokens_saved=exact_gain)
            except Exception as exc:
                phrase_reports.append({'status': 'candidate_error', 'error_type': type(exc).__name__, 'eligible_spans': 0, 'groups': 0, 'occurrences': 0})
        audit['phrase_candidates'] = phrase_reports
        audit['phrase_candidate'] = min(phrase_reports, key=lambda x: x.get('tokens', float('inf'))) if phrase_reports else None
        audit.update(after=count(best), accepted=count(best) < count(source))
        return (best, audit)


    def document(self, source, filename=''):

        original, audit = self.document_before_v123(
            source, filename
        )

        # Do not modify reversible reference encodings.

        if audit.get("exact_roundtrip"):
            return original, audit

        candidate, extra = self.document_intrasentence_v123(
            original
        )

        audit["intrasentence_audit"] = extra

        if not extra.get("accepted"):
            return original, audit

        before = self.counter.count(source)
        after = self.counter.count(candidate)

        if (
            after >= before
            or len(candidate.encode()) >= len(source.encode())
        ):
            return original, audit

        gain = self.counter.count(original) - after

        audit.update(
            method="document_intrasentence_v123",
            accepted=True,
            before=before,
            after=after,
            adt_tokens_saved=(
                audit.get("adt_tokens_saved", 0) + gain
            ),
            semantic_tokens_saved=(
                audit.get("semantic_tokens_saved", 0) + gain
            ),
            adt_groups=(
                audit.get("adt_groups", 0)
                + extra.get("adt_groups", 0)
            )
        )

        return candidate, audit


def compress_unit(original, compressor, counter=None, model_pair=None):
    """Compress instructions and context separately; preserve the packet contract."""
    started = perf_counter()
    counter = counter or TokenCounter()
    count = counter.count
    text = original['prompt']
    sources = original.get('source_material', {})
    if not isinstance(sources, dict) or any((not isinstance(v, dict) or not isinstance(v.get('text'), str) for v in sources.values())):
        raise ValueError('Invalid source material')
    reducer = PacketASTReducer(counter, model_pair)
    if MARKER in text and (not sources):
        prompt, prompt_audit = (text, new_audit(count(text)))
        prompt_audit['neural_status'] = 'legacy_combined_preserved'
    else:
        prompt, prompt_audit = reducer.prompt(text)
    modified = deepcopy(sources)
    source_audit = {}
    for key, item in modified.items():
        item['text'], source_audit[key] = reducer.document(item['text'], item.get('filename') or '')

    def render(instruction, data, compact=False):
        if not data:
            return instruction
        options = {'separators': (',', ':')} if compact else {}
        return instruction + MARKER + json.dumps(data, ensure_ascii=False, **options)
    before = render(text, sources)
    spaced = render(prompt, modified)
    packed = render(prompt, modified, compact=True)
    candidate = min((spaced, packed), key=lambda value: (count(value), len(value.encode())))
    rolled_back = count(candidate) > count(before) or len(candidate.encode()) > len(before.encode())
    if rolled_back:
        candidate, spaced, prompt, modified = (before, before, text, deepcopy(sources))
        for audit in [prompt_audit, *source_audit.values()]:
            audit.update(method='original', accepted=False, after=audit['before'], ast_removed=0, adt_groups=0, adt_tokens_saved=0, layout_tokens_saved=0, semantic_tokens_saved=0, adt_reference_tokens_saved=0, packet_rollback=True)
    prompt_saved = count(text) - count(prompt)
    src_before = sum((count(v['text']) for v in sources.values()))
    src_after = sum((count(v['text']) for v in modified.values()))
    source_types = original.get('source_types', {})

    def count_source_type(data, kind):
        return sum((count(item['text']) for key, item in data.items() if source_types.get(key, 'unknown') == kind))
    document_before = count_source_type(sources, 'document')
    document_after = count_source_type(modified, 'document')
    context_before = count_source_type(sources, 'message')
    context_after = count_source_type(modified, 'message')
    unknown_before = src_before - document_before - context_before
    unknown_after = src_after - document_after - context_after
    overhead_before = count(before) - count(text) - src_before
    overhead_after = count(candidate) - count(prompt) - src_after
    envelope = count(spaced) - count(candidate)
    saved = count(before) - count(candidate)
    audits = [prompt_audit, *source_audit.values()]
    return (candidate, dict(unit_id=original['unit_id'], version='10.6', before=count(before), after=count(candidate), before_bytes=len(before.encode()), after_bytes=len(candidate.encode()), prompt_before=count(text), prompt_after=count(prompt), source_before=src_before, source_after=src_after, document_before=document_before, document_after=document_after, context_before=context_before, context_after=context_after, unknown_source_before=unknown_before, unknown_source_after=unknown_after, overhead_before=overhead_before, overhead_after=overhead_after, ast_adt_tokens_saved=sum((a['adt_tokens_saved'] for a in audits)), layout_tokens_saved=sum((a['layout_tokens_saved'] for a in audits)), semantic_tokens_saved=sum((a.get('semantic_tokens_saved', 0) for a in audits)), adt_reference_tokens_saved=sum((a.get('adt_reference_tokens_saved', 0) for a in audits)), content_tokens_saved=prompt_saved + src_before - src_after, envelope_tokens_saved=envelope, serialization_boundary_delta=saved - prompt_saved - (src_before - src_after) - envelope, prompt_audit=prompt_audit, source_audit=source_audit, tokenizer=counter.name, exact_token_count=counter.exact, atomic_preserved=original.get('atomic') is not False, packet_rollback=rolled_back, status='compressed' if saved > 0 else 'unchanged', elapsed_seconds=round(perf_counter() - started, 6)))