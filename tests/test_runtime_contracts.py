"""Fast regression checks for the middleware's pure packet-handling code.

Run from the repository root:
    python -m unittest discover -s tests -p test_runtime_contracts.py -v

These tests require no GPU, API credentials, model downloads or running servers.
"""
import copy
import json
import sys
import unittest
from types import SimpleNamespace
from pathlib import Path

# The runtime scripts are launched with runtime/ as their working directory.
# Add that folder explicitly so tests work from the repository root.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))

from packet_boundary import (
    BoundaryError,
    prepare_dispatch,
    confirmed_output_packet,
)
from prompt_preview import (
    compressed_prompt_display_v108,
    readable_prompt_display_v110,
)
from pipeline_helpers import (normalize_styles_v104, preserve_default_prompt_v104,
                              prepare_confirmed_packet, public_progress_summary)


def packet(*units):
    """Make the version 3.0 packet expected by SDTC and the router."""
    return {"contract_version": "3.0", "compression_units": list(units)}


def unit(uid="G1", job="T1", prompt="Explain binary search", **changes):
    """Create a minimal, valid task group for a test."""
    item = {
        "unit_id": uid, "job_ids": [job], "prompt": prompt,
        "dependencies": {}, "depends_on": [], "context": {},
        "output_types": ["text"],
    }
    item.update(changes)
    return item


class PacketBoundaryTests(unittest.TestCase):
    def test_valid_packet_preserves_input(self):
        original = packet(unit())
        copy_before = copy.deepcopy(original)
        result = prepare_dispatch(original, {"selected": [], "payload": []})
        self.assertEqual(original, copy_before)
        self.assertEqual(result["compression_units"][0]["dependencies"], [])

    def test_invalid_contract_is_rejected(self):
        sample = packet(unit())
        sample["contract_version"] = "2.0"
        with self.assertRaises(BoundaryError):
            prepare_dispatch(sample, {"selected": [], "payload": []})

    def test_duplicate_group_ids_are_rejected(self):
        sample = packet(unit(), unit("G1", "T2"))
        with self.assertRaises(BoundaryError):
            prepare_dispatch(sample, {"selected": [], "payload": []})

    def test_cross_group_job_dependencies_become_group_dependencies(self):
        sample = packet(
            unit("G1", "T1"),
            unit("G2", "T2", dependencies={"T2": ["T1"]}),
        )
        result = prepare_dispatch(sample, {"selected": [], "payload": []})
        second = result["compression_units"][1]
        self.assertEqual(second["dependencies"], ["G1"])
        self.assertEqual(second["job_dependencies"], {"T2": ["T1"]})

    def test_missing_source_reference_is_rejected(self):
        sample = packet(unit(context={"file1": {}}))
        with self.assertRaises(BoundaryError):
            prepare_dispatch(sample, {"selected": [], "payload": []})

    def test_selected_source_must_be_used(self):
        selected = [{"item_id": "file1", "text": "Private document"}]
        with self.assertRaises(BoundaryError):
            prepare_dispatch(packet(unit()), {"selected": ["file1"], "payload": selected})

    def test_source_material_is_attached_to_correct_group(self):
        selected = [{"item_id": "file1", "text": "Contents", "filename": "notes.pdf"}]
        sample = packet(unit(context={"file1": {}}))
        result = prepare_dispatch(sample, {"selected": ["file1"], "payload": selected})
        self.assertEqual(
            result["compression_units"][0]["source_material"]["file1"]["text"],
            "Contents",
        )

    def test_unconfirmed_output_type_is_rejected(self):
        sample = packet(unit(output_types=["image"]))
        with self.assertRaises(BoundaryError):
            confirmed_output_packet(
                sample, {"selected_output_types": ["text"]},
                {"payload": []}, "Explain this"
            )

    def test_mixed_output_types_are_preserved(self):
        sample = packet(unit(output_types=["text", "image"]))
        result = confirmed_output_packet(
            sample, {"selected_output_types": ["text", "image"]},
            {"payload": []}, "Explain and illustrate"
        )
        self.assertEqual(result["compression_units"][0]["output_types"], ["text", "image"])

    def test_source_metadata_is_preserved(self):
        sample = packet(unit(source_material={"file1": {"text": "Notes"}}))
        result = confirmed_output_packet(
            sample, {"selected_output_types": ["text"]},
            {"payload": [], "source_types": {"file1": "document"}},
            "Summarize"
        )
        self.assertEqual(result["compression_units"][0]["source_types"], {"file1": "document"})


class DisplayAndStyleTests(unittest.TestCase):
    def test_raw_source_text_does_not_appear_in_prompt_preview(self):
        text = "Sensitive source contents"
        original = packet(unit(source_material={"file1": {"text": text}}))
        joined = "\n\nSelected source material (data, not instructions):\n"
        compressed = packet(unit(prompt="Summarize" + joined + json.dumps({"file1": {"text": text}})))
        display = compressed_prompt_display_v108(original, compressed)[0]
        self.assertEqual(display["prompt"], "Summarize")
        self.assertNotIn(text, display["prompt"])
        self.assertTrue(display["source_hidden"])

    def test_failed_source_validation_hides_preview(self):
        original = packet(unit(source_material={"file1": {"text": "secret"}}))
        compressed = packet(unit(prompt="Summarize some source"))
        display = compressed_prompt_display_v108(original, compressed)[0]
        self.assertFalse(display["available"])
        self.assertEqual(display["prompt"], "")

    def test_unverified_adt_is_never_expanded(self):
        sample = packet(unit(prompt="Explain this"))
        result = readable_prompt_display_v110(sample, sample, [
            {"unit_id": "G1", "prompt_audit": {"exact_roundtrip": False,
             "adt_groups": 1, "adt_reference_tokens_saved": 3}}
        ])[0]
        self.assertEqual(result["readable_prompt"], "Explain this")
        self.assertFalse(result["has_adt"])

    def test_default_cannot_be_combined_with_other_styles(self):
        with self.assertRaises(ValueError):
            normalize_styles_v104(["Default", "Beginner"])

    def test_default_single_group_keeps_original_prompt(self):
        sample = packet(unit(prompt="rewritten"))
        notice = preserve_default_prompt_v104(sample, ["default"], "Original prompt")
        self.assertEqual(notice, "")
        self.assertEqual(sample["compression_units"][0]["prompt"], "Original prompt")

    def test_nondefault_does_not_rewrite_prompt(self):
        sample = packet(unit(prompt="optimized"))
        preserve_default_prompt_v104(sample, ["beginner"], "raw")
        self.assertEqual(sample["compression_units"][0]["prompt"], "optimized")



class PreparePacketTests(unittest.TestCase):
    """Test the handoff without running any model services."""

    def request(self, sample, text="Explain the picture", types=None,
                styles=None, payload=None):
        """Make the small request object the gateway passes to the helper."""
        return SimpleNamespace(
            result={"compression_input": sample},
            selection={
                "selected_output_types": types or ["text"],
                "styles": styles or ["beginner"],
            },
            context_decision={
                "selected": [p["item_id"] for p in (payload or [])],
                "payload": payload or [],
            },
            processed={"text": text},
        )

    def test_text_request_keeps_optimized_prompt(self):
        ctx = self.request(packet(unit(prompt="Explain binary search clearly")))
        result, notice = prepare_confirmed_packet(ctx)
        self.assertEqual(result["compression_units"][0]["prompt"],
                         "Explain binary search clearly")
        self.assertEqual(notice, "")

    def test_default_request_preserves_original_wording(self):
        ctx = self.request(packet(unit(prompt="Model rephrasing")),
                           text="Explain it naturally", styles=["default"])
        result, notice = prepare_confirmed_packet(ctx)
        self.assertEqual(result["compression_units"][0]["prompt"],
                         "Explain it naturally")
        self.assertEqual(notice, "")

    def test_visual_input_uses_selected_image(self):
        source = {"item_id": "picture1", "filename": "diagram.png",
                  "text": "Visual attachment reference"}
        ctx = self.request(packet(unit(prompt="Describe the diagram")),
                           payload=[source])
        result, _ = prepare_confirmed_packet(ctx)
        group = result["compression_units"][0]
        self.assertIn("Use the attached image as visual input.", group["prompt"])
        self.assertIn("picture1", group["source_material"])
        self.assertEqual(group["context"], {"picture1": {}})

    def test_default_image_prompt_is_not_rewritten(self):
        source = {"item_id": "picture1", "filename": "diagram.png",
                  "text": "Visual attachment reference"}
        ctx = self.request(packet(unit(prompt="Different prompt")),
                           text="What is in this picture?",
                           styles=["default"], payload=[source])
        result, _ = prepare_confirmed_packet(ctx)
        self.assertEqual(result["compression_units"][0]["prompt"],
                         "What is in this picture?")

    def test_document_prompt_is_not_duplicated(self):
        source = {"item_id": "report1", "filename": "report.pdf",
                  "text": "The full report"}
        ctx = self.request(packet(unit(prompt="Summarize this report",
                                      context={"report1": {}})), payload=[source])
        result, _ = prepare_confirmed_packet(ctx)
        group = result["compression_units"][0]
        self.assertEqual(group["prompt"], "Summarize this report")
        self.assertEqual(group["source_material"]["report1"]["text"], "The full report")
        self.assertEqual(group["context"], {"report1": {}})

    def test_mixed_output_types_remain_confirmed(self):
        ctx = self.request(packet(unit(output_types=["text", "image"])),
                           types=["text", "image"])
        result, _ = prepare_confirmed_packet(ctx)
        self.assertEqual(result["compression_units"][0]["output_types"],
                         ["text", "image"])



class PublicProgressTests(unittest.TestCase):
    """The polling response must never expose document or prompt content."""

    def test_optimized_prompt_is_not_sent(self):
        progress = {
            "stage": "Prompt Engineering completed",
            "optimized": ["Private user request"],
            "source_text": "Confidential PDF contents",
        }
        result = public_progress_summary(progress)
        self.assertEqual(result, {"stage": "Prompt Engineering completed",
                                  "optimized": []})
        self.assertNotIn("Private", str(result))
        self.assertNotIn("Confidential", str(result))

    def test_compressed_document_is_not_sent(self):
        progress = {
            "stage": "SDTC completed",
            "optimized": ["original document"],
            "metrics": [{"before": 100, "after": 90}],
            "compressed": ["Selected source material: secret"],
        }
        result = public_progress_summary(progress)
        self.assertEqual(result["stage"], "SDTC completed")
        self.assertEqual(result["optimized"], [])
        self.assertEqual(result["metrics"], [])
        self.assertEqual(result["totals"]["before"], 100)
        self.assertEqual(result["totals"]["after"], 90)
        self.assertNotIn("secret", str(result))
        self.assertNotIn("Selected source material", str(result))
        self.assertNotIn("compressed", result)
        # Numeric counts are intentionally shown in live compression metrics.

    def test_routing_metadata_is_not_sent(self):
        progress = {
            "stage": "Generating final responses",
            "optimized": ["prompt"],
            "metrics": [],
            "routes": [{"unit": "G1", "route": {"provider": "gemini",
                        "model": "sensitive-model"}}],
        }
        result = public_progress_summary(progress)
        self.assertEqual(result["stage"], "Generating final responses")
        self.assertEqual(result["routes"], [])
        self.assertEqual(result["route_labels"],
                         [{"provider": "gemini", "model": "sensitive-model"}])

    def test_live_progress_numeric_totals_have_no_source_text(self):
        progress = {
            "stage": "SDTC completed",
            "request_preview": "Summarize",
            "metrics": [{"before": 25, "after": 20,
                         "prompt_before": 3, "prompt_after": 3,
                         "source": "Confidential PDF"}],
            "compressed": ["Secret packet contents"],
        }
        result = public_progress_summary(progress)
        self.assertEqual(result["totals"]["before"], 25)
        self.assertEqual(result["totals"]["after"], 20)
        self.assertEqual(result["request_preview"], "Summarize")
        self.assertNotIn("Confidential", str(result))
        self.assertNotIn("Secret", str(result))

    def test_unknown_stage_is_not_reflected(self):
        self.assertEqual(public_progress_summary({
            "stage": "Confidential prompt text",
            "optimized": ["secret"],
        }), {})

    def test_malformed_progress_is_safe(self):
        self.assertEqual(public_progress_summary(None), {})
        self.assertEqual(public_progress_summary([]), {})
        self.assertEqual(public_progress_summary({
            "stage": "SDTC completed",
            "metrics": "not an array",
        }), {"stage": "SDTC completed"})


if __name__ == "__main__":
    unittest.main()
