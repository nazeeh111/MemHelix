"""Regression checks exercise the installed code and on-disk state, including after reopening."""

from __future__ import annotations

import base64
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from memhelix import Manager, Memory
from memhelix.__main__ import demo
from memhelix.fixtures import document, swatch
from memhelix.media import checksum
from memhelix.policy import MODEL_DIR, SYNONYMS


class Persistence(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "memory.sqlite"
        self.base = Manager.load(MODEL_DIR / "starter.json")
        self.candidate = Manager.load()

    def assertGone(self, store, ids, terms):
        for uid in ids:
            with self.assertRaises(KeyError):
                store.inspect(uid, raw=True)
            for table in ("sources", "cards", "postings"):
                self.assertIsNone(
                    store.db.execute(f"SELECT 1 FROM {table} WHERE id=?", (uid,)).fetchone()
                )
        for word in terms:
            self.assertEqual(store.ask(word)["evidence"], [])
            self.assertIsNone(
                store.db.execute(
                    "SELECT 1 FROM postings WHERE term=?", (word.casefold(),)
                ).fetchone()
            )
            self.assertNotIn(word, json.dumps(store.revisions()))
        self.assertTrue(store.audit()["valid"])

    def test_deleted_memory_stays_absent_after_migration_and_rollback(self):
        with Memory(self.path, manager=self.base) as store:
            live = store.put("chat", "retainable")
            dead = store.put("task", "flintquartz")
            first = store.put("outcome", "reedwillow", parents=[dead])
            second = store.put("document", "claybrick", parents=[first, live])
            old = store.put("chat", "oldcedar")
            store.migrate(self.candidate)
            self.assertEqual(store.ask("flintquartz")["evidence"], [dead])
            store.expire(first)
            new = store.correct(old, "newcedar")
            self.assertEqual(set(store.delete(dead)), {dead, first, second})
        for mode in ("selective", "rebuild", "rollback", "rebuild", "rollback"):
            with Memory(self.path) as store:
                if mode == "rollback":
                    store.rollback(1)
                else:
                    store.migrate(self.candidate, mode=mode)
                self.assertGone(
                    store,
                    (dead, first, second, old),
                    ("flintquartz", "reedwillow", "claybrick", "oldcedar"),
                )
                self.assertEqual(store.ask("newcedar")["evidence"], [new])
                self.assertEqual(store.inspect(new)["text"], "newcedar")
                self.assertEqual({r["id"] for r in store.list()}, {new, live})
                for term in ("flintquartz", "oldcedar", "reedwillow"):
                    with self.assertRaisesRegex(ValueError, "withdrawn"):
                        store.put("chat", term)

    def test_shared_concept_postings_follow_individual_sources(self):
        # "dispatch" is absent from all inputs. Only the selected recipe creates this hit.
        alias = SYNONYMS["dispatch"]
        with Memory(self.path, manager=self.base) as store:
            old = store.put("chat", "Redclover", title="Courier")
            child = store.put("document", "Delivery = Windlass", parents=[old])
            other = store.put("chat", "Route = Greenfinch")
            self.assertEqual(store.ask("dispatch")["evidence"], [])
            store.migrate(self.candidate)
            self.assertEqual(set(store.ask("dispatch")["evidence"]), {old, child, other})
            fixed = store.correct(old, "Mintgrove", title="")
            self.assertNotIn(alias, store.inspect(fixed)["keys"])
            self.assertEqual(store.ask("dispatch")["evidence"], [other])
            store.migrate(self.base, mode="rebuild")
        with Memory(self.path) as store:
            self.assertEqual(store.ask("dispatch")["evidence"], [])
            store.rollback(2)
            self.assertGone(store, (old, child), ("redclover", "windlass"))
            self.assertEqual(store.ask("mintgrove")["evidence"], [fixed])
            self.assertEqual(store.ask("dispatch")["evidence"], [other])
            store.delete(other)
            store.migrate(self.candidate, mode="rebuild")
            store.rollback(2)
        with Memory(self.path) as store:
            self.assertGone(store, (old, child, other), ("redclover", "windlass", "greenfinch"))
            self.assertIsNone(
                store.db.execute("SELECT 1 FROM postings WHERE term=?", (alias,)).fetchone()
            )
            self.assertEqual(store.ask("dispatch")["evidence"], [])
            self.assertEqual(store.ask("mintgrove")["evidence"], [fixed])

    def test_atomicity_on_bad_input_and_midway_failure(self):
        with Memory(self.path, manager=self.base) as s:
            uid = s.put("chat", "earlier")
            child = s.put("chat", "dependent", parents=[uid])
            with self.assertRaises(ValueError):
                s.correct(uid, "")
            with self.assertRaises(ValueError):
                s.put_session(
                    [{"kind": "chat", "body": "uncommitted"}, {"kind": "other", "body": "?"}]
                )
            self.assertEqual(s.inspect(child)["parents"], [uid])
            self.assertEqual(s.ask("uncommitted")["evidence"], [])
            self.assertEqual(s.audit()["retired"], 0)
            original = s._materialize

            def fail(card, *args, **kwargs):
                if card.source.id == child:
                    raise RuntimeError("interrupted")
                return original(card, *args, **kwargs)

            with patch.object(s, "_materialize", fail), self.assertRaises(RuntimeError):
                s.migrate(self.candidate, mode="rebuild")
            self.assertEqual(len(s.revisions()), 1)
            self.assertTrue(s.audit()["valid"])

    def test_live_reader_during_migration_and_stale_writer(self):
        with Memory(self.path, manager=self.base) as a, Memory(self.path) as b:
            uid = a.put("chat", "Orchid meeting room = Indigo")
            start = threading.Event()
            resume = threading.Event()
            errors = []
            original = a._materialize

            def pause(*args, **kwargs):
                res = original(*args, **kwargs)
                start.set()
                if not resume.wait(30):
                    raise TimeoutError()
                return res

            def change():
                try:
                    with patch.object(a, "_materialize", pause):
                        a.migrate(self.candidate, mode="rebuild", expected=1)
                except Exception as exc:
                    errors.append(exc)

            writer = threading.Thread(target=change)
            writer.start()
            try:
                self.assertTrue(start.wait(30))
                before = b.ask("Orchid meeting room?")
                self.assertEqual((before["revision"], before["source"]), (1, uid))
            finally:
                resume.set()
                writer.join(30)
            self.assertFalse(writer.is_alive())
            self.assertFalse(errors)
            self.assertEqual(b.ask("Orchid meeting room?")["revision"], 2)
            with self.assertRaisesRegex(ValueError, "stale"):
                b.rollback(1, expected=1)

    def test_selective_reuses_compatible_keys_and_expiry_is_distinct(self):
        with Memory(self.path, manager=self.base) as s:
            uid = s.put("chat", "keepword")
            live = s.put("document", "sunword")
            s.put("chat", "seedword", parents=[uid])
            s.expire(uid)
            receipt = s.migrate(self.base)
            self.assertEqual((receipt["reused"], receipt["rewritten"]), (3, 0))
            self.assertFalse(s.inspect(uid)["raw_available"])
            self.assertTrue(s.verify(uid, b"keepword"))
            self.assertFalse(s.verify(uid, b"wrong"))
            self.assertEqual(s.migrate(self.candidate, mode="rebuild")["excluded"], 2)
            self.assertEqual(s.ask("keepword")["evidence"], [])
            self.assertEqual(s.ask("seedword")["evidence"], [])
            self.assertEqual(s.ask("sunword")["evidence"], [live])
            s.rollback(1)
            self.assertEqual(s.ask("keepword")["evidence"], [uid])
            s.delete(uid)
            s.rollback(1)
            self.assertEqual(s.ask("keepword")["evidence"], [])
            self.assertEqual(s.ask("seedword")["evidence"], [])

    def test_media_verification_and_rebuild(self):
        with Memory(self.path) as s:
            photo = swatch("red")
            pdf = document("Transit pass = Driftwood", "Pickup desk = Maple")
            f = s.put("image", photo, media="image/png", title="Exhibition")
            d = s.put("document", pdf, media="application/pdf")
            s.migrate(self.base, mode="rebuild")
            self.assertIn("red", s.inspect(f)["text"])
            self.assertIn("Driftwood", s.inspect(d)["text"])
            self.assertEqual(s.inspect(d)["locator"]["pages"][0]["page"], 1)
            for uid, original in [(f, photo), (d, pdf)]:
                detail = s.inspect(uid, raw=True)
                self.assertEqual(base64.b64decode(detail["body_b64"]), original)
                self.assertEqual(checksum(original), detail["sha256"])
                self.assertTrue(s.verify(uid, original))
            s.db.execute("UPDATE sources SET body=? WHERE id=?", (b"changed", f))
            with self.assertRaisesRegex(ValueError, "digest"):
                s.inspect(f)

    def test_availability_isolation_and_replay(self):
        with Memory(self.path, "a") as a, Memory(self.path, "b") as b:
            task = a.put("task", "Wren pick up", at=4)
            b.put("chat", "Wren pick up")
            with self.assertRaises(ValueError):
                a.put("outcome", "tomorrow", parents=[task], at=4)
            with self.assertRaises(ValueError):
                a.put("chat", "backdated", at=3)
            with self.assertRaises(KeyError):
                b.inspect(task)
            with self.assertRaises(KeyError):
                b.put("outcome", "other", parents=[task])
            self.assertEqual(a.ask("tomorrow")["evidence"], [])
            receipt = a.put("outcome", "tomorrow", at=7, parents=[task])
            self.assertEqual(a.inspect(receipt)["available"], 7)
            a.delete(task)
            a.rollback(1)
            self.assertTrue(b.ask("Wren")["evidence"])
            self.assertEqual(a.list(), [])

    def test_unknown_database_is_not_initialized(self):
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE existing(x)")
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            Memory(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(
                db.execute("SELECT name FROM sqlite_master").fetchall(), [("existing",)]
            )

    def test_demo(self):
        result = demo(self.path)
        self.assertEqual(result["audit"]["retired"], 3)
        self.assertEqual(result["initial_room"], "Lakeview")
        self.assertEqual(result["answers"][0]["answer"], "Indigo")
        self.assertEqual(result["answers"][-1]["action"]["value"], "North-19")
        self.assertIsNone(result["outcome_before_receipt"])
        self.assertTrue(result["audit"]["valid"])
        phases = result["phases"]
        self.assertEqual([r["revision"] for r in phases], [1, 2, 2, 2, 3, 4, 5])
        self.assertEqual([r["live"] for r in phases], [7, 7, 8, 6, 6, 6, 6])
        self.assertEqual([r["receipt"] for r in phases], ["pending"] * 2 + ["received"] * 5)
        self.assertEqual([r["room"] for r in phases], ["Lakeview"] * 3 + ["Indigo"] * 4)
        self.assertEqual([r["retired"] for r in phases], [0] * 3 + [3] * 4)
        with self.assertRaisesRegex(ValueError, "new database"):
            demo(self.path)


if __name__ == "__main__":
    unittest.main()
