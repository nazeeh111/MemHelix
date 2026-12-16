"""Verify the submitted sources, generated measurements and the actual PDF in the SDK."""

import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from pypdf import PdfReader

from memhelix.canonical import inspect_questions
from memhelix.evolution import Manager
from memhelix.fixtures import swatch
from research.bundle import TEX
from study.tables import Article

FOLDER = Path("paper")


class Manuscript(unittest.TestCase):
    def test_every_citation_and_table_is_in_the_submission(self):
        with zipfile.ZipFile(FOLDER / "arxiv-source.zip") as package:
            self.assertIsNone(package.testzip())
            self.assertEqual(tuple(package.namelist()), TEX)
            for name in TEX:
                self.assertEqual(package.read(name), (FOLDER / name).read_bytes())
        self.assertEqual((FOLDER / "values.tex").read_text(), Article(Path("evidence")).generate())
        main = (FOLDER / "main.tex").read_text()
        refs = (FOLDER / "references.tex").read_text()
        cited = {k for group in re.findall(r"\\cite\{([^}]+)\}", main) for k in group.split(",")}
        entries = re.findall(r"\\bibitem\{([^}]+)\}", refs)
        self.assertEqual(cited, set(entries))
        self.assertEqual(len(set(entries)), len(entries))
        self.assertEqual(len(entries), 28)
        for block in refs.split(r"\bibitem")[1:]:
            self.assertIn(r"\href{https://", block)
        self.assertIn(r"\begin{abstract}", main)
        self.assertIn(r"\begin{equation}", main)
        reader = PdfReader(FOLDER / "paper.pdf")
        self.assertEqual(
            reader.metadata.title,
            "Which Answers Survive a Memory Withdrawal? Exact Replay and Audit Costs for Adaptive Retrieval",
        )
        for number, page in enumerate(reader.pages, 1):
            words = page.extract_text()
            self.assertGreater(len(words), 1000, f"page {number} needs inspection")
            self.assertNotIn("??", words)
            self.assertNotIn("\x00", words)
            self.assertNotIn("MemHelix", words)

    def test_real_paper_withdraws_its_derived_sources_and_feedback(self):
        body = (FOLDER / "paper.pdf").read_bytes()
        with tempfile.TemporaryDirectory() as base:
            db = Path(base) / "read.sqlite"
            with Manager(db) as m:
                uid = m.add(
                    "document",
                    body,
                    media_type="application/pdf",
                    value="Memory Withdrawal",
                    scope="article",
                )
                self.assertEqual(m.original(uid), body)
                self.assertEqual(
                    m.answer("subject", scope="article")["value"], "Memory Withdrawal"
                )
                record = m.inspect(uid)
                self.assertEqual(
                    len(record["data"]["locator"]["pages"]),
                    len(PdfReader(FOLDER / "paper.pdf").pages),
                )
                image = m.add(
                    "image",
                    swatch("teal"),
                    media_type="image/png",
                    title="Cover proof",
                    parents=[uid],
                    scope="print",
                )
                receipt = m.add(
                    "outcome", b"Approved teal", value="teal", parents=[image], scope="print"
                )
                self.assertEqual(m.inspect(uid)["children"], [image])
                self.assertEqual(m.inspect(image)["children"], [receipt])
                other = m.add("chat", b"Standalone invoice paid", value="paid", scope="invoice")
                issued = m.issue("proof", scope="print", split="fit")
                m.deliver(issued["uid"], label="teal", parents=[receipt])
                gate = m.issue("subject", scope="article", split="gate")
                m.deliver(gate["uid"], success=True)
                m.seal()
                self.assertEqual(set(m.inspect()["lessons"]), {issued["uid"], gate["uid"]})
                self.assertEqual(m.answer("proof", scope="print")["value"], "teal")
                m.withdraw(uid)
                m.rebuild()
                m.rollback(0)
            with Manager(db) as m:
                for cutoff in (1, 0, 1):
                    m.rollback(cutoff)
                    self.assertEqual(m.inspect()["inputs"], [other])
                    self.assertEqual(m.inspect()["lessons"], [])
                    self.assertEqual(m.answer("payment", scope="invoice")["value"], "paid")
                    for scope in ("article", "print"):
                        self.assertEqual(m.answer("proof", scope=scope)["status"], "decline")
                        answer = inspect_questions(m, "proof", scope=scope)
                        self.assertEqual(answer["fixed"], [])
                        self.assertTrue(all(not x["sources"] for x in answer["alternatives"]))
                    for id_ in (uid, image, receipt):
                        with self.assertRaises(KeyError):
                            m.original(id_)
                        with self.assertRaises(KeyError):
                            m.inspect(id_)
                    self.assertTrue(m.validate())
