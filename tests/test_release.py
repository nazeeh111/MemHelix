import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memhelix.policy import MODEL_DIR, digest
from memhelix.preview import walkthrough
from memhelix.trials import decisions, describe
from research.decisions import trace
from research.freeze import TRAINING, unpack, verify


class Release(unittest.TestCase):
    def test_deployment_matches_trial_archive(self):
        obj, models = verify()
        packaged = decisions()
        self.assertEqual(packaged, trace(unpack(TRAINING), 11))
        parent = packaged["starter"]
        self.assertEqual(obj["spec"]["selected"]["service"]["11"]["E0"], parent)
        self.assertIn("Promoted", describe(packaged))
        for trial in packaged["trials"]:
            self.assertEqual(trial["parent"], parent)
            model = models[parent]
            used = [row["edit"] for row in packaged["trials"][: trial["round"] - 1]]
            fields = (
                "old",
                "image",
                "short_plan",
                "low_overlap",
                "action",
                "false_recall",
                "retrieval",
                "abstained",
                "wrong_source",
                "extraction",
                "failure_rate",
                "abstention_rate",
                "installed_concepts",
                "installed_facets",
                "installed_recency",
                "installed_precision",
                "installed_replay",
                "installed_contrast",
            )
            report = [trial["training_diagnosis"][k] for k in fields]
            patch_name, _ = model.propose(report, exclude=(*used, "contrast", "replay"))
            self.assertEqual(patch_name, trial["edit"])
            candidate = models[trial["candidate"]]
            self.assertEqual(model.recipe.with_patch(patch_name), candidate.recipe)
            if trial["accepted"]:
                parent = trial["candidate"]
        self.assertEqual(parent, packaged["deployed"])
        self.assertEqual(parent, digest(json.loads((MODEL_DIR / "manager.json").read_text())))

    def test_broken_seal_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "corrupt.json"
            bad.write_text(json.dumps({"digest": "tampered", "spec": {}}))
            with (
                patch("research.freeze.INDEX", bad),
                self.assertRaisesRegex(ValueError, "corrupted"),
            ):
                verify()

    def test_portable_inspector(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "preview.html"
            walkthrough(out)
            text = out.read_text()
            self.assertIn("Recorded migration", text)
            self.assertIn("Cobalt-73", text)
            self.assertIn("Orchid courier outcome?", text)
            self.assertNotIn("Lakeview", text)
            self.assertNotIn("ghostword", text)
            self.assertNotIn("lodestar", text)
            self.assertIn('"state":"received"', text)
            self.assertNotIn("fetch(", text)
            self.assertNotIn(str(Path.home()) + "/", text)
            with self.assertRaises(ValueError):
                walkthrough(out)
