"""Bounded spelling correction; optional local masked-language model."""
import os
import logging
import re
from functools import lru_cache
from threading import Lock
from textblob.en import spelling
from rapidfuzz.distance import DamerauLevenshtein
from rapidfuzz import process


class ContextScorer:
    """Load a prepared INT8 ONNX model once; score single-token candidates."""
    def __init__(self, model_path):
        from pathlib import Path
        import numpy as np
        import onnxruntime as ort
        from transformers import AutoTokenizer
        self.np = np
        folder = Path(model_path)
        self.tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        options = ort.SessionOptions()
        options.intra_op_num_threads = max(1, int(os.getenv('ASKLY_ONNX_THREADS', '2')))
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(folder / 'model.int8.onnx'), sess_options=options, providers=['CPUExecutionProvider'])
        self.lock = Lock()

    def score(self, left, right, candidates):
        tok = self.tokenizer
        ids = {w: tok.encode(w, add_special_tokens=False) for w in candidates}
        ids = {w: v[0] for w, v in ids.items() if len(v) == 1 and v[0] != tok.unk_token_id}
        if not ids:
            return {}
        batch = tok(left + ' ' + tok.mask_token + ' ' + right, return_tensors='np', truncation=True, max_length=256)
        positions = self.np.flatnonzero(batch['input_ids'][0] == tok.mask_token_id)
        if len(positions) != 1:
            return {}
        feeds = {i.name: batch[i.name].astype(self.np.int64) for i in self.session.get_inputs()}
        with self.lock:
            logits = self.session.run(['logits'], feeds)[0][0, positions[0]]
        shifted = logits - logits.max()
        scores = shifted - self.np.log(self.np.exp(shifted).sum())
        return {w: float(scores[i]) for w, i in ids.items()}


class SpellCorrector:
    WORD = re.compile(r"[A-Za-z]+")
    PROTECTED = re.compile(r"```[\s\S]*?```|`[^`]*`|https?://\S+|\S*[/\\@_=<>]\S*|\b\w+(?:\.\w+)+\b|\b[A-Za-z]*\d\w*\b")
    MAX_CHECKS = 24
    MAX_CONTEXT_CHECKS = 8

    def __init__(self, scorer=None):
        spelling.load()
        self.words = tuple(spelling.keys())
        path = os.getenv('ASKLY_SPELL_MODEL')
        self.scorer = scorer
        if scorer is None and path:
            try:
                self.scorer = ContextScorer(path)
            except Exception:
                logging.getLogger(__name__).exception('Contextual model unavailable; using dictionary mode')

    @staticmethod
    def is_subsequence(short, long):
        letters = iter(long)
        return all(letter in letters for letter in short)

    @lru_cache(maxsize=4096)
    def candidates(self, word):
        matches = process.extract(word, self.words,
                                  scorer=DamerauLevenshtein.distance,
                                  score_cutoff=3 if len(word) == 3 else 2 if len(word) >= 4 else 1,
                                  limit=None)
        ranked = sorted(matches, key=lambda item: (item[1], -spelling[item[0]]))
        near = [w for w, d, _ in ranked if d == 1 and len(w) >= 2][:64]
        missing = [w for w, d, _ in ranked if d == 1 and len(w) > len(word)
                   and self.is_subsequence(word, w)]
        farther = [w for w, d, _ in ranked if d == 2 and len(word) >= 4][:48]
        completions = [w for w, d, _ in ranked if len(word) >= 3 and w.startswith(word) and d > 1][:32]
        return tuple(dict.fromkeys(missing + near + farther + completions))

    def rank_candidates(self, word, scores):
        ranked = []
        for candidate, score in scores.items():
            distance = DamerauLevenshtein.distance(word, candidate)
            # Missing letters are common in short typed prompts. Prefer them
            # softly, rather than forcing a particular replacement.
            missing = len(candidate) > len(word) and self.is_subsequence(word, candidate)
            bonus = 1.8 if missing and len(word) <= 3 else 0.0
            penalty = 0.35 * distance if missing else 1.1 * distance
            ranked.append((score + bonus - penalty, candidate))
        return sorted(ranked, reverse=True)

    @lru_cache(maxsize=4096)
    def basic(self, word):

        # Detect accidental repeated letters.
        if word not in spelling:

            repeated = set()

            for match in re.finditer(r"([a-z])\1+", word):

                position = match.end() - 1

                candidate = (
                    word[:position] +
                    word[position + 1:]
                )

                if candidate in spelling:
                    repeated.add(candidate)

            if len(repeated) == 1:
                candidate = next(iter(repeated))

                if spelling[candidate] >= 100:
                    return candidate

        candidates = self.candidates(word)
        if not candidates:
            return word
        distance = min(DamerauLevenshtein.distance(word, w) for w in candidates)
        near = [w for w in candidates if DamerauLevenshtein.distance(word, w) == distance]
        best = max(near, key=lambda w: spelling[w])
        return best if spelling[best] / sum(spelling[w] for w in near) >= .9 else word

    def correct(self, text):
        if any(c.isalpha() and not c.isascii() for c in text):
            return text, []
        if re.search(r'(?m)^\s*(def |class |import |from |#include|return )|\b(?:spelling|spell|verbatim|exactly)\b', text, re.I):
            return text, []
        protected = iter(self.PROTECTED.finditer(text))
        span = next(protected, None)
        changes, pieces = [], []
        cursor = checks = contextual = 0
        for match in self.WORD.finditer(text):
            while span and span.end() <= match.start():
                span = next(protected, None)
            word = match.group()

            # Preserve common technical abbreviations.
            if word.lower() in {
                'ai', 'ml', 'dl', 'nlp', 'cnn', 'rnn',
                'lstm', 'llm', 'gpt', 'api', 'sql',
                'gpu', 'cpu', 'html', 'css', 'json',
                'onnx', 'rag', 'sdtc', 'ast', 'adt',
                'uml', 'http', 'https', 'tcp', 'udp',
                'fastapi', 'qwen', 'pytorch', 'numpy'
            }:
                continue

            if span and span.start() < match.end():
                continue
            if len(word) < 2 or len(word) > 32 or not word.islower() or word in spelling:
                continue
            if checks >= self.MAX_CHECKS:
                break
            checks += 1
            replacement = self.basic(word) if len(word) > 2 or not self.scorer else word
            if self.scorer and len(word) <= 3:
                replacement = word
            if self.scorer and contextual < self.MAX_CONTEXT_CHECKS and (len(word) <= 3 or replacement == word):
                contextual += 1
                candidates = self.candidates(word)
                left = (''.join(pieces) + text[cursor:match.start()])[-240:]
                right = text[match.end():match.end()+240]
                try:
                    scores = self.scorer.score(left, right, candidates)
                except Exception:
                    logging.getLogger(__name__).exception('Context scoring failed; preserving ambiguous word')
                    scores = {}
                ranked = self.rank_candidates(word, scores)
                if ranked and (len(ranked) > 1 and ranked[0][0] - ranked[1][0] >= 1.0) and scores[ranked[0][1]] >= -9:
                    replacement = ranked[0][1]
                else:
                    replacement = word
            if replacement != word:
                pieces.extend((text[cursor:match.start()], replacement))
                cursor = match.end()
                changes.append({'original': word, 'corrected': replacement})
        pieces.append(text[cursor:])
        return ''.join(pieces), changes
