"""Check the paper bundle and perform a real article ingestion round trip."""

from __future__ import annotations

import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from pypdf import PdfReader

from memhelix import Manager, Memory
from memhelix.policy import MODEL_DIR
from research.bundle import TEX


class Paper(unittest.TestCase):
    def test_source_matches_and_citations_resolve(self):
        folder = Path("pilot")
        with zipfile.ZipFile(folder / "arxiv-source.zip") as archive:
            self.assertEqual(tuple(archive.namelist()), TEX)
            for f in TEX:
                self.assertEqual(archive.read(f), (folder / f).read_bytes())
        source = (folder / "main.tex").read_text()
        refs = (folder / "references.tex").read_text()
        cited = {k for group in re.findall(r"\\cite\{([^}]+)\}", source) for k in group.split(",")}
        published = re.findall(r"\\bibitem\{([^}]+)\}", refs)
        self.assertEqual(set(published), cited)
        self.assertEqual(len(published), len(set(published)))
        self.assertEqual(len(published), 11)
        pdf = PdfReader(folder / "paper.pdf")
        self.assertEqual(len(pdf.pages), 10)
        for page in pdf.pages:
            text = page.extract_text()
            self.assertGreater(len(text), 1200)
            self.assertNotIn("??", text)
            self.assertNotIn("MemHelix", text)

    def test_article_lifecycle(self):
        body = Path("pilot/paper.pdf").read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.sqlite"
            with Memory(path, manager=Manager.load(MODEL_DIR / "starter.json")) as store:
                uid = store.put(
                    "document", body, media="application/pdf", title="Memory revisions manuscript"
                )
                excerpt = store.inspect(uid)
                self.assertEqual(len(excerpt["locator"]["pages"]), 10)
                self.assertTrue(store.verify(uid, body))
                self.assertIn(uid, store.ask("Memory revisions manuscript")["evidence"])
                store.migrate(Manager.load())
                self.assertTrue(store.verify(uid, body))
                store.migrate(Manager.load(), mode="rebuild")
                store.delete(uid)
                store.rollback(1)
            with Memory(path) as store:
                self.assertEqual(store.audit()["live"], 0)
                self.assertEqual(store.ask("Memory revisions manuscript")["evidence"], [])
