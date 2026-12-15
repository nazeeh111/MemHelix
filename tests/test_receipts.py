import json
import unittest
from io import StringIO

from memhelix import Manager, Memory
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

    def test_joint_result_cannot_select_for_either_task(self):
        with Memory(":memory:") as db:
            first = db.put("task", "Sort carnations", at=1)
            second = db.put("task", "Choose irises", at=2)
            note = db.put("document", "Florist delivery note", at=2)
            shared = db.put("outcome", "Flower count = 11", parents=[first, second, note], at=2)
            for change in (
                lambda: None,
                lambda: db.migrate(Manager.load()),
                lambda: db.rollback(1),
            ):
                change()
                for task in (first, second):
                    info = receipt(db, task)
                    self.assertEqual(info["state"], "conflict")
                    self.assertEqual(info["evidence"], [shared])
                    self.assertIsNone(info["action"])
                    self.assertIsNone(info["answer"])
            corrected = db.correct(shared, "Carnation count = 11", parents=[first, note])
            self.assertEqual(receipt(db, first)["source"], corrected)
            self.assertEqual(receipt(db, first)["action"]["value"], "11")
            self.assertEqual(receipt(db, second)["state"], "pending")
            db.delete(note)
            db.rollback(1)
            self.assertEqual(receipt(db, first)["state"], "pending")

    def test_plain_outcome_never_fabricates_a_selector(self):
        with Memory(":memory:") as db:
            with self.assertRaises(TypeError):
                receipt(db, None)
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
