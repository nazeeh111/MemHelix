import tempfile
import unittest
from unittest.mock import patch

from memhelix import Manager, Memory
from memhelix.policy import MODEL_DIR
from research import migration
from research.population import generated
from research.reindex import Rewrite


class ExtractedEvidence(unittest.TestCase):
    def test_equal_inputs_with_raw_expiry(self):
        history = generated("unit-equal-input", 8)
        starter = Manager.load(MODEL_DIR / "starter.json")
        args = (history, 8, starter, Manager.load(), "selective", True)

        # A count tie can hide swapped successes. Compare each read in this separate
        # regression fixture, using the content digest in place of random store UUIDs.
        def run(store_type):
            trace = []
            original = Memory.ask

            def read(db, question, **kwargs):
                result = original(db, question, **kwargs)
                proof = result["citation"]
                ranked = tuple(
                    (db.inspect(h["id"])["sha256"], h["score"], h["plan"], h["matched"])
                    for h in result["hits"]
                )
                trace.append(
                    (
                        result["clock"],
                        result["revision"],
                        question,
                        result["answer"],
                        result["action"],
                        proof["sha256"] if proof else None,
                        ranked,
                    )
                )
                return result

            with (
                tempfile.TemporaryDirectory() as folder,
                patch.object(migration, "Memory", store_type),
                patch.object(Memory, "ask", read),
            ):
                metrics = migration.paired_store(*args, folder=folder)
            return metrics, trace

        old, first = run(Memory)
        fresh, second = run(Rewrite)
        self.assertGreater(len(first), len(history.later))
        self.assertEqual({r[1] for r in first}, {1, 2, 3})
        self.assertEqual(first, second)
        self.assertEqual(fresh["expired"], 8)
        self.assertEqual(fresh["switch"]["rewritten"], fresh["switch"]["scanned"])
        self.assertEqual(fresh["switch"]["decoded_bytes"], 0)
        self.assertTrue(fresh["switch"]["matched_cards"])
        self.assertEqual(fresh["switch"]["selective_reused"], old["switch"]["reused"])
        for field in ("correct", "useful", "retained", "remaining", "rolled", "checks"):
            self.assertEqual(old[field], fresh[field])
