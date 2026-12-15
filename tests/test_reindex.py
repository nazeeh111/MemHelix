import tempfile
import unittest
from unittest.mock import patch

from memhelix import Manager
from memhelix.policy import MODEL_DIR
from research import migration
from research.population import generated
from research.reindex import Rewrite


class ExtractedEvidence(unittest.TestCase):
    def test_equal_inputs_with_raw_expiry(self):
        history = generated("unit-equal-input", 8)
        starter = Manager.load(MODEL_DIR / "starter.json")
        args = (history, 8, starter, Manager.load(), "selective", True)
        with tempfile.TemporaryDirectory() as folder:
            old = migration.paired_store(*args, folder=folder)
            with patch.object(migration, "Memory", Rewrite):
                fresh = migration.paired_store(*args, folder=folder)
        self.assertEqual(fresh["expired"], 8)
        self.assertEqual(fresh["switch"]["rewritten"], fresh["switch"]["scanned"])
        self.assertEqual(fresh["switch"]["decoded_bytes"], 0)
        self.assertTrue(fresh["switch"]["matched_cards"])
        self.assertEqual(fresh["switch"]["selective_reused"], old["switch"]["reused"])
        for field in ("correct", "useful", "retained", "remaining", "rolled", "checks"):
            self.assertEqual(old[field], fresh[field])
