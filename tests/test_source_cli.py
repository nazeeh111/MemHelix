"""Exercise the same local verification command used for a supplied original."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from memhelix import Manager, Memory
from memhelix.__main__ import main
from memhelix.fixtures import swatch


class SourceCommand(unittest.TestCase):
    def test_supplied_original_across_withdrawal(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "store.sqlite"
            original = Path(folder) / "original.png"
            payload = swatch()
            with Memory(path) as db:
                uid = db.put("image", payload, title="Packing slip", media="image/png")

            def verify(payload, expected):
                original.write_bytes(payload)
                args = ["memhelix", "verify", "--db", str(path), uid, str(original)]
                output = io.StringIO()
                with redirect_stdout(output), patch("sys.argv", args):
                    self.assertEqual(main(), 0 if expected else 1)
                self.assertEqual(
                    json.loads(output.getvalue()), {"verified": expected, "source": uid}
                )

            verify(payload, True)
            verify(swatch("blue"), False)
            with Memory(path) as db:
                db.expire(uid)
                db.migrate(Manager.load(), mode="rebuild")
                self.assertIsNone(db.inspect(uid)["plan"])
            verify(payload, True)
            with Memory(path) as db:
                db.delete(uid)
                db.rollback(1)
            verify(payload, False)
