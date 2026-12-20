"""Isolated regression tests for SDTC adjacent-word redundancy validation."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "token_compression_layer"))
from askly_layer.packet_ast_v99 import PacketASTReducer
from askly_layer.tokenizer import TokenCounter


class FakeMini:
    def encode(self, texts, **kwargs):
        # Cosine similarity 0.8413: below the general 0.85 cutoff.
        assert len(texts) == 2
        return np.array([[1.0, 0.0], [0.8413, (1 - 0.8413 ** 2) ** 0.5]])


class AdjacentDuplicateRegressionTests(unittest.TestCase):
    def setUp(self):
        self.reducer = PacketASTReducer(TokenCounter(), (FakeMini(), object()))
        self.patches = [
            patch("askly_layer.packet_ast_v99._within_model", return_value=True),
            patch("askly_layer.packet_ast_v99._nli_batch", return_value=[True]),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_adjacent_explain_repeat_uses_narrow_similarity_exception(self):
        original = "explain explain me this"
        updated, audit = self.reducer.internal_repeat_v121(original)
        self.assertEqual(updated, "explain me this")
        self.assertTrue(audit["accepted"])
        self.assertEqual(audit["method"], "internal_repeat_semantic")
        self.assertEqual(audit["neural_status"], "secondary_entailment_validated")

    def test_other_semantic_edits_retain_general_085_cutoff(self):
        audit = {"embedded_nodes": 0, "pairs_checked": 0, "nli_directions": 0}
        accepted = self.reducer.validate_secondary_semantic(
            [("explain explain me this", "explain me this")], audit)
        self.assertFalse(accepted)
        self.assertEqual(audit["neural_status"], "full_prompt_similarity_rejected")

    def test_nli_rejection_still_blocks_duplicate(self):
        with patch("askly_layer.packet_ast_v99._nli_batch", return_value=[False]):
            updated, audit = self.reducer.internal_repeat_v121("explain explain me this")
        self.assertEqual(updated, "explain explain me this")
        self.assertFalse(audit["accepted"])

    def test_protected_emphasis_does_not_compress(self):
        updated, audit = self.reducer.internal_repeat_v121("very very important")
        self.assertEqual(updated, "very very important")
        self.assertFalse(audit["accepted"])


if __name__ == "__main__":
    unittest.main()
