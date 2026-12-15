import base64
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from memhelix.evolution import Manager
from memhelix.evolution.__main__ import execute
from memhelix.evolution.demo import batch, demo
from memhelix.fixtures import swatch


class Deployment(unittest.TestCase):
    def test_demo_ambiguity_then_teaching_withdrawal(self):
        with Manager() as m:
            events = dict(demo(m))
            conflict = events["Two possible histories"]
            self.assertEqual(conflict["status"], "ambiguous")
            self.assertIsNone(conflict["value"])
            self.assertEqual(len(conflict["witnesses"]), 2)
            self.assertTrue(conflict["audit"]["exact"])
            self.assertEqual(conflict["audit"]["worst"], 1)
            self.assertEqual({w["answer"] for w in conflict["witnesses"]}, {"lilac", "teal"})
            self.assertEqual(events["Agreement despite policy uncertainty"]["policies"], 2)
            self.assertEqual(events["Adjudicated result"]["value"], "teal")
            self.assertEqual(events["Withdraw a training receipt"]["value"], "lilac")
            self.assertEqual(events["Waiting for a delayed receipt"]["status"], "decline")

    def test_deleted_absent_after_migration_restart_and_rollback(self):
        marker = "quiet-cobalt-7281"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "work.sqlite"
            with Manager(path) as m, Manager(path) as observer:
                parent = m.add("chat", marker.encode(), value=marker, scope="erased")
                linked = m.add(
                    "document", b"memo cobalt", value="cobalt", parents=[parent], scope="memo"
                )
                delayed = m.issue("later", scope="memo", split="gate", parents=[linked])["uid"]
                image = m.add("image", swatch(), media_type="image/png", scope="image")
                original = m.add("chat", b"kept green", value="green", scope="other")
                revised = m.correct(original, "chat", b"kept brown", value="brown", scope="other")
                for role in ("fit", "gate"):
                    key = m.issue("erased", scope="erased", split=role, parents=[parent])["uid"]
                    m.deliver(key, label=marker, parents=[linked])
                m.seal()
                self.assertEqual(observer.answer("erased", scope="erased")["value"], marker)
                info = m.withdraw(parent)
                self.assertEqual(info["retired"], 5)
                self.assertEqual(observer.answer("erased", scope="erased")["value"], "")
                with self.assertRaises(KeyError):
                    observer.deliver(delayed, label="later")
                self.assertEqual(observer.inspect()["inputs"], [image, revised])
                self.assertTrue(observer.validate())
            with Manager(path) as m:
                for epoch in (0, 1, 0, 1):
                    m.rollback(epoch)
                    m.rebuild()
                    self.assertTrue(m.validate())
                    self.assertEqual(m.answer("erased", scope="erased")["status"], "decline")
                    self.assertEqual(m.answer("other", scope="other")["value"], "brown")
                    self.assertFalse(m.inspect()["lessons"])
                    self.assertNotIn(marker, json.dumps(m.inspect()))
                    self.assertNotIn(marker, str(m._log.index.data))
                    self.assertNotIn(marker, str(m._serve.index.data))
                    for uid in (original, parent, linked, delayed):
                        with self.assertRaises(KeyError):
                            m.inspect(uid)
                        with self.assertRaises(KeyError):
                            m.original(uid)
                self.assertEqual(m.original(image), swatch())
                self.assertEqual(m.original(revised), b"kept brown")
            # Only the active DB and these synthetic bytes are checked. No forensic claim.
            self.assertNotIn(marker.encode(), path.read_bytes())

    def test_external_label_survives_independent_source_removal(self):
        with Manager() as m:
            example = m.add("chat", b"red", value="red", scope="test")
            independent = m.issue("red", scope="test", split="fit")["uid"]
            derived = m.issue("red", scope="test", split="gate")["uid"]
            m.deliver(independent, label="green")
            m.deliver(derived, success=False)
            m.seal()
            self.assertEqual(m.inspect(derived)["data"]["excluded"], "red")
            m.withdraw(example)
            self.assertEqual(m.inspect()["lessons"], [independent])
            self.assertEqual(m.inspect(independent)["data"]["known"], "green")
            self.assertFalse(any(m.inspect(independent)["current"]["hits"]))
            self.assertTrue(m.validate())

    def test_failed_correction_rolls_back_both_indexes(self):
        with Manager() as m:
            parent = m.add("chat", b"hello blue", value="blue")
            child = m.add("document", b"green", value="green", parents=[parent])
            before = m.inspect()["version"]
            with self.assertRaises(ValueError):
                m.correct(parent, "chat", b"broken", value="missing")
            self.assertEqual(m.inspect()["version"], before)
            self.assertEqual(m.original(child), b"green")
            self.assertEqual(m.inspect(parent)["children"], [child])
            self.assertEqual(m.answer("hello")["value"], "blue")
            self.assertTrue(m.validate())

    def test_feedback_arrival_and_revision_cutoffs(self):
        with Manager(epochs=2) as m:
            for slot in ("f", "g", "later"):
                batch(m, slot, "teal")
            pending = m.issue("finish", scope="later", split="gate")["uid"]
            fit = m.issue("finish", scope="f", split="fit")["uid"]
            gate = m.issue("finish", scope="g", split="gate")["uid"]
            with self.assertRaises(ValueError):
                m.deliver(fit, success=True)
            m.deliver(fit, label="blue")
            m.deliver(gate, success=False)
            m.seal()
            self.assertEqual(m.deliver(pending, label="teal")["epoch"], 1)
            fixed = m.correct_label(fit, "teal")
            self.assertNotIn(fit, m.inspect()["lessons"])
            self.assertEqual(m.inspect(fixed)["data"]["epoch"], 1)
            m.seal()
            m.rollback(1)
            self.assertEqual(m.inspect()["reach"]["final"], (m.inspect()["reach"]["initial"],))
            with self.assertRaises(ValueError):
                m.issue("later", split="fit")
            with self.assertRaises(ValueError):
                m.adjudicate(gate, "lilac")
            m.adjudicate(gate, "teal")
            m.rollback(2)
            self.assertTrue(m.validate())

    def test_rpc_roundtrip_and_invalid_inputs(self):
        with Manager() as m:
            image = base64.b64encode(swatch("green")).decode()
            req = dict(op="add", kind="image", body_b64=image, media_type="image/png", scope="g")
            uid = execute(m, req)
            self.assertEqual(execute(m, dict(op="original", uid=uid)), {"body_b64": image})
            self.assertEqual(
                execute(m, dict(op="answer", text="image", scope="g"))["value"], "green"
            )
            with self.assertRaises(ValueError):
                execute(m, {**req, "value": "blue"})
            with self.assertRaises(ValueError):
                execute(m, dict(op="_sync"))
            execute(m, dict(op="withdraw", ids=[uid]))
            self.assertTrue(execute(m, dict(op="validate")))

    def test_foreign_database_and_evidence_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "workspace.sqlite"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE foreign_data(content TEXT)")
            db.close()
            with self.assertRaises(ValueError):
                Manager(path)
            managed = Path(tmp) / "new.sqlite"
            with Manager(managed, reader="plurality") as m:
                uid = m.add("chat", b"purple", value="purple")
            with self.assertRaises(ValueError):
                Manager(managed, reader="first")
            with sqlite3.connect(managed) as db:
                db.execute("UPDATE mh_record SET body=?", (b"blue",))
            db.close()
            with Manager(managed) as m:
                with self.assertRaises(ValueError):
                    m.original(uid)
                with self.assertRaises(ValueError):
                    m.validate()
