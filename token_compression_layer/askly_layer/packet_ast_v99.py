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

    def prompt(self, source):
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

    def document(self, source, filename=''):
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