"""Keep evaluation data separate without downloading third-party files."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("collect_maps", ROOT / "scripts/collect_maps.py")
collector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)


class CorpusManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT / "data/external/manifest.json").read_text(encoding="utf-8"))

    def test_committed_manifest_has_30_maps_per_split(self):
        self.assertEqual(collector.validate_manifest(self.manifest), {"development": 30, "holdout": 30})

    def test_related_events_cannot_cross_splits(self):
        dev = next(x for x in self.manifest["maps"] if x["split"] == "development")
        held_out = next(x for x in self.manifest["maps"] if x["split"] == "holdout")
        held_out["group_id"] = dev["group_id"]
        with self.assertRaisesRegex(ValueError, "Group crosses splits"):
            collector.validate_manifest(self.manifest)

    def test_renamed_duplicate_file_or_event_is_rejected(self):
        for field in ("sha256", "event_group"):
            with self.subTest(field=field):
                changed = copy.deepcopy(self.manifest)
                changed["maps"][1][field] = changed["maps"][0][field]
                with self.assertRaisesRegex(ValueError, f"Duplicate {field}"):
                    collector.validate_manifest(changed)

    def test_render_page_must_exist(self):
        pdf = next(x for x in self.manifest["maps"] if x["format"] == "pdf")
        pdf["map_page"] = pdf["pdf_pages"] + 1
        with self.assertRaisesRegex(ValueError, "Invalid PDF map page"):
            collector.validate_manifest(self.manifest)

    def test_original_cannot_be_silently_removed_from_count(self):
        self.manifest["legacy_development_maps"] = []
        with self.assertRaisesRegex(ValueError, "Split counts do not match"):
            collector.validate_manifest(self.manifest)

    def test_changed_download_is_rejected(self):
        entry = {"bytes": 3, "sha256": collector.hashlib.sha256(b"abc").hexdigest()}
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            collector.verify_bytes(b"abd", entry)


if __name__ == "__main__":
    unittest.main()
