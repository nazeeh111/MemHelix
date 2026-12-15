from io import StringIO
import json
import unittest

from memhelix import Memory, Manager
from memhelix.receipts import receipt, stdio


class TaskReceipts(unittest.TestCase):
    def test_unrelated_result_cannot_complete_a_task(self):
        with Memory(":memory:") as db:
            first = db.put("task", "Harbor proof = proposed")
            second = db.put("task", "Harbor return = requested")
            db.put("outcome", "Harbor proof = red", parents=[second])
            self.assertEqual(receipt(db, first)["state"], "pending")
            self.assertIsNone(receipt(db, first)["action"])
            result = db.put("outcome", "Harbor proof = blue", parents=[first])
            self.assertEqual(receipt(db, first)["source"], result)
            other = db.put("outcome", "Harbor proof = gold", parents=[first])
            self.assertEqual(receipt(db, first)["state"], "conflict")
            self.assertIsNone(receipt(db, first)["action"])
            db.delete(other)
            correct = db.correct(result, "Harbor proof = green")
            db.migrate(Manager.load())
            db.rollback(1)
            self.assertEqual(receipt(db, first)["action"]["value"], "green")
            db.expire(correct)
            db.migrate(Manager.load(), mode="rebuild")
            self.assertEqual(receipt(db, first)["state"], "unavailable")
            db.delete(correct)
            db.rollback(1)
            self.assertEqual(receipt(db, first)["state"], "pending")
            db.delete(first)
            with self.assertRaises(KeyError):
                receipt(db, first)

    def test_plain_outcome_never_fabricates_a_selector(self):
        with Memory(":memory:") as db:
            job = db.put("task", "Collect crate")
            uid = db.put("outcome", "Customer unavailable", parents=[job])
            data = StringIO()
            stdio(db, [json.dumps({"operation": "receipt", "args": {"uid": job}})], data)
            result = json.loads(data.getvalue())["result"]
            self.assertEqual(result["state"], "received")
            self.assertEqual(result["source"], uid)
            self.assertIsNone(result["action"])
            with self.assertRaises(ValueError):
                receipt(db, uid)
