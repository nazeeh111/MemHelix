"""A child exits without cleanup on either side of the SQLite commit boundary."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from memhelix.evolution import Manager
from memhelix.fixtures import document, swatch

# The only target is the parent test's generated, temporary database.
WORKER = """
import os, sys
from memhelix.evolution import Manager
path, mode, uid = sys.argv[1:]
m = Manager(path)
if mode == "uncommitted":
    original = m._compile
    def stop(**kw):
        original(**kw)
        assert m.db.in_transaction
        assert not m.db.execute("SELECT 1 FROM mh_record WHERE uid=?", (uid,)).fetchone()
        os._exit(51)
    m._compile = stop
    m.withdraw(uid)
elif mode == "committed":
    m.withdraw(uid)
    assert not m.db.in_transaction
    os._exit(52)
elif mode == "correction":
    m.correct(uid, "document", b"Revised orange", value="orange", scope="quote")
    assert not m.db.in_transaction
    os._exit(53)
elif mode == "rebuild":
    m.rebuild()
    m.rollback(0)
    assert not m.db.in_transaction
    os._exit(54)
raise AssertionError("unexpected worker mode or operation")
"""


class Restart(unittest.TestCase):
    def test_interrupted_repair_and_committed_withdrawal(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "restart.sqlite"

            def child(mode, uid, code):
                proc = subprocess.run(
                    [sys.executable, "-c", WORKER, str(db), mode, uid],
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                self.assertEqual(proc.returncode, code, proc.stderr)

            with Manager(db) as observer:
                chat = observer.add("chat", b"Draft teal", value="teal", scope="job")
                image = observer.add(
                    "image", swatch(), media_type="image/png", parents=[chat], scope="job"
                )
                result = observer.add(
                    "outcome", b"Approved teal", value="teal", parents=[image], scope="job"
                )
                quote = observer.add(
                    "document",
                    document("Quote red"),
                    media_type="application/pdf",
                    value="red",
                    scope="quote",
                )
                lesson = observer.issue("color", scope="job", split="fit")["uid"]
                observer.deliver(lesson, label="teal", parents=[result])
                gate = observer.issue("color", scope="job", split="gate")["uid"]
                observer.deliver(gate, success=True)
                observer.seal()
                pending = observer.issue("status", scope="job", split="fit", parents=[chat])["uid"]
                old = observer.inspect()
                child("uncommitted", chat, 51)
                # There was no committed withdrawal. Recover the whole old transaction.
                self.assertEqual(observer.inspect(), old)
                with Manager(db) as cold:
                    self.assertEqual(cold.original(result), b"Approved teal")
                    self.assertTrue(cold.validate())
                child("committed", chat, 52)
                self.assertEqual(observer.answer("color", scope="job")["status"], "decline")
                self.assertEqual(observer.inspect()["inputs"], [quote])
                self.assertEqual(observer.inspect()["lessons"], [])
                self.assertEqual(observer.inspect()["pending"], [])
                child("correction", quote, 53)
                self.assertEqual(observer.answer("color", scope="quote")["value"], "orange")
                child("rebuild", quote, 54)
                self.assertEqual(observer.inspect()["cutoff"], 0)
            with Manager(db) as reopened:
                for cutoff in (1, 0, 1):
                    reopened.rollback(cutoff)
                    for uid in (chat, image, result, quote, lesson, gate, pending):
                        with self.assertRaises(KeyError):
                            reopened.inspect(uid)
                    self.assertTrue(reopened.validate())
                    self.assertEqual(reopened.answer("color", scope="job")["status"], "decline")
                    self.assertEqual(reopened.answer("color", scope="quote")["value"], "orange")
