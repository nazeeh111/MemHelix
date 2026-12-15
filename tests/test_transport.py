import unittest

from memhelix import Memory
from memhelix.fixtures import document
from memhelix.media import decode
from memhelix.policy import Source
from research.migration import ingest
from research.population import FILL, Session


class DocumentRoundTrip(unittest.TestCase):
    def test_all_prefixes_survive_standard_encoding(self):
        with Memory(":memory:") as store:
            for i, lead in enumerate(FILL, 1):
                payload = document((lead + " hall = River-23").strip())
                extracted, _ = decode("document", payload, "application/pdf")
                s = Source(str(i), "document", extracted, i)
                ids = {}
                ingest(store, Session((s,), ()), ids, 0)
                self.assertTrue(store.verify(ids[s.id], payload))
                self.assertEqual(store.inspect(ids[s.id])["text"], s.text)
