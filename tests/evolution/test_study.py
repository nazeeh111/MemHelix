"""Generated public fixtures exercise registration and scoring without held-out inputs."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path

from memhelix.evolution.index import Evidence, Index, Question
from study import seal
from study.adapt import adapt
from study.baselines import bm25
from study.choice import SAMPLE, transfer
from study.data import LEARN, PENDING, sgd_rows
from study.evaluate import METRICS, score_task
from study.studio import orders, studio_history


class Stub:
    def pick(self, prompt, n):
        if not 2 <= n <= 4 or "\n" in prompt:
            raise ValueError("invalid test interface")
        return 0, 10, 0.01, 0.01


class Study(unittest.TestCase):
    def test_separate_dialogue_identity_and_future_sources(self):
        row = (
            True,
            ((0, "user", "I need blue", "blue"), (1, "offer", "What about red", "red")),
            2,
            "color",
            "I will pick it up",
            "blue",
        )
        evidence, training, t = sgd_rows([row])
        more, pending, _ = sgd_rows([row], offset=t, prefix="u")
        index = Index(evidence + more)
        self.assertNotEqual(training[0].q.uid, pending[0].q.uid)
        self.assertNotEqual(training[0].q.scope, pending[0].q.scope)
        self.assertLess(training[0].q.at, more[0].at)
        self.assertFalse(set(index.observe(training[0].q).hits[4]) & {v.uid for v in more})

    def test_locality_is_necessary(self):
        # Equal-length documents. Plum starts rarer. Removing a pear outside
        # the top three equalizes IDF and lets the newest document win.
        words = ["pear", "plum", "plum", "pear", "pear"]
        index = Index(Evidence(str(i), i, w, w) for i, w in enumerate(words))
        q = Question("q", 6, "pear plum")
        self.assertEqual(bm25(index, q, "first"), "plum")
        self.assertEqual(index.observe(q).choices[0], "pear")
        index.remove(["0"])
        self.assertEqual(bm25(index, q, "first"), "pear")
        self.assertEqual(index.observe(q).choices[0], "pear")

    def test_registered_contract(self):
        self.assertEqual(len(seal.verify()), 64)

    def test_generated_run_and_integrity(self):
        h = studio_history(3, "practice")
        self.assertEqual((len(h.learning), len(h.pending)), (LEARN, PENDING))
        a = adapt(h, 11)
        self.assertEqual(set(a["scenarios"]), {"random", "influence", "uncited"})
        for v in a["scenarios"].values():
            self.assertIn(v["policy"]["fresh"], v["possible"])
            self.assertEqual(
                v["work"]["query"]["refreshed_rows"], v["work"]["lists"]["refreshed_rows"]
            )
            self.assertLessEqual(v["work"]["lists"]["lists"], v["work"]["query"]["lists"])
        extra, trials, _ = orders(h.index, "practice-check", 10, offset=h.last)
        b = score_task(h, extra, trials, a)
        for case in b["scenarios"].values():
            for models in case["scores"].values():
                for key in ("consistent", "quarter", "terminal_1", "essential_2", "uniform_4"):
                    m = dict(zip(METRICS, models[key]))
                    self.assertEqual(m["wrong_replay"], 0)
                    self.assertEqual(m["definite"] + m["ambiguous"], 10)
                    self.assertEqual(m["no_source"], 0)
        lm = transfer(h, extra, trials, a, Stub())
        self.assertEqual(sum(not v["extra"] for v in lm["records"]), SAMPLE)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "phase.json.gz"
            seal.pack(a, output)
            self.assertEqual(seal.digest(seal.unpack(output)), seal.digest(a))
            obj = json.loads(gzip.decompress(output.read_bytes()))
            obj["data"]["seed"] += 1
            output.write_bytes(gzip.compress(json.dumps(obj).encode()))
            with self.assertRaisesRegex(ValueError, "checksum"):
                seal.unpack(output)
