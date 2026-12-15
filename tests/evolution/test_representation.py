import tempfile
import unittest
from pathlib import Path

from memhelix.evolution import Manager


class Representation(unittest.TestCase):
    def test_live_phrase_index_install_and_retirement(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "phrases.sqlite"
            with Manager(path) as m:
                phrase = m.add("document", b"cedar crest hub town atlas green", value="green")
                reverse = m.add("document", b"crest cedar red", value="red")
                outside = m.add("chat", b"retained", value="retained", scope="other")
                self.assertEqual(m.answer("cedar crest")["value"], "red")
                self.assertIsNone(m._serve.index.data[phrase][2])
                costs = m.inspect()["migration"]
                # Independent judgments are retained while the candidate source can be revoked.
                for kind in ("fit", "gate"):
                    issued = m.issue("cedar crest", split=kind)
                    self.assertEqual(issued["decision"]["options"][0]["sources"], [reverse])
                    m.deliver(issued["uid"], label="green")
                result = m.seal()
                self.assertEqual((result["compiled"], result["reused"]), (2, 1))
                self.assertEqual(result["fields"], costs["fields"] + 2)
                self.assertIn(("cedar", "crest"), m._serve.index.data[phrase][2])
                self.assertEqual(m.answer("cedar crest")["options"][0]["sources"], [phrase])
                self.assertEqual(m.answer("cedar crest")["value"], "green")
                self.assertTrue(m.validate())
                change = m.withdraw(phrase)
                self.assertEqual(change["work"]["direct_lessons"], 0)
                self.assertEqual(change["work"]["refreshed_rows"], 2)
                self.assertNotIn(2, change["migration"]["unscoped"])
                self.assertIsNone(m._serve.index.data[reverse][2])
                self.assertNotIn(phrase, m._serve.index.sources)
                self.assertNotIn(phrase, m._log.index.data)
                self.assertNotIn(phrase, m._log.reverse)
                self.assertEqual(m.original(outside), b"retained")
                self.assertEqual(m.answer("cedar crest")["value"], "red")
            with Manager(path) as m:
                for cutoff in (0, 1):
                    m.rollback(cutoff)
                    m.rebuild()
                    self.assertNotIn(phrase, m.inspect()["inputs"])
                    self.assertNotIn("phrases", m.answer("cedar crest", explain=True)["programs"])
                    self.assertTrue(m.validate())
