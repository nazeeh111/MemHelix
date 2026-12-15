"""Tests require only generated data and the small packaged models."""

import hashlib
import tempfile
import unittest
from pathlib import Path

import numpy as np

from memhelix import Manager
from memhelix.policy import Recipe
from memhelix.reader import rank
from research import learn
from research.credit_control import FullReplay
from research.evaluate import verify_blob
from research.heldout import delivery, ranked_bank, read_comparison
from research.metrics import build, evaluate, paired
from research.online import prequential, stream
from research.population import generated


class Evaluation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = generated("unit-fixture", 12)
        cls.m = Manager.load()

    def test_receipt_becomes_available_only_at_delivery(self):
        h, m = self.h, self.m
        results = delivery(m, h, build(m, h))
        for r in results.values():
            self.assertEqual([r[k]["n"] for k in ("before", "after", "still_pending")], [6, 6, 2])
            self.assertEqual(r["before"]["positive"], 0)
            self.assertEqual(r["after"]["negative"], 0)

    def test_future_feedback_cannot_change_prior_actions(self):
        rows = list(stream("unit", 0))
        alt = [(src, q, 1 - target) for src, q, target in rows]
        _, a = prequential(self.m, rows, True)
        _, b = prequential(self.m, alt, True)
        self.assertEqual(a[:2], b[:2])
        self.assertEqual([p[2] for p in a[:4]], [0, 0, 1, 2])
        _, fixed = prequential(self.m, rows, False)
        _, fixed_alt = prequential(self.m, alt, False)
        self.assertEqual(fixed, fixed_alt)

    def test_fast_read_matches_reference_including_ties(self):
        h = self.h
        managers = {a: self.m.clone(Recipe(), rule=a) for a in ("bm25", "raw", "full")}
        managers["learned"] = self.m
        rows, n = read_comparison(h, {1: managers, 2: managers}, True)
        self.assertEqual(n, 8)
        for name, m in managers.items():
            cards = build(m, h)
            now = cards[-1].source.at + 1
            ranked = ranked_bank(cards, m, now)
            for q in h.later:
                self.assertEqual(
                    ranked(q.question), rank(q.question, cards, m.recipe, now, m.rule)
                )
        for row in rows:
            ref = evaluate(managers[row["arm"]], h, row["reader"], groups=True)
            for field in ("correct", "action_ok", "answer_ok", "unsupported", "f1", "by_group"):
                self.assertEqual(ref[field], row[field])
            self.assertEqual(row["cost"]["reused"], row["seed"] == 2)

    def test_credit_cap_excludes_last_supported_write(self):
        s = self.h.sessions[3]
        env = FullReplay([], s, self.m.recipe, False)
        choices = np.full((8, len(s.sources)), 2)
        scores = env.run(choices)
        partial, n = learn.Rewards.marginal(env, choices, scores)
        self.assertTrue(all(r[-1] is None for r in partial))
        self.assertEqual(n, 32)
        full, n = env.marginal(choices, scores)
        self.assertTrue(all(v is not None for row in full for v in row))
        self.assertEqual(n, 40)

    def test_clipped_gradient_numerically(self):
        from memhelix.policy import softmax

        logits = np.array([[0.1, 0.3, 0.2, 0.1], [-1, 0.5, -0.1, 0.8]])
        start = softmax(logits * 0.2)
        ref = softmax(logits * -0.4)
        a = np.array([[0, 1, 1], [2, 0, 3]])
        c = np.array([[-1.0, 1.0, 0.0], [1.0, 0.4, -0.1]])

        def loss(z):
            p = softmax(z)
            ids = np.arange(2)[:, None]
            ratio = p[ids, a] / start[ids, a]
            return (
                -np.minimum(ratio * c, np.clip(ratio, 0.8, 1.2) * c).mean()
                + learn.KL * np.sum(p * np.log(p / ref)) / 2
            )

        analytic, _, _ = learn.loss_gradient(softmax(logits), start, ref, a, c)
        for i in range(logits.size):
            dx = np.zeros_like(logits)
            dx.flat[i] = 1e-5
            self.assertAlmostEqual(
                analytic.flat[i], (loss(logits + dx) - loss(logits - dx)) / 2e-5, places=6
            )

    def test_paired_bootstrap_does_not_break_matches(self):
        a = np.arange(20).reshape(4, 5)
        r = paired(a, a + 2)
        self.assertEqual((r["mean"], r["lo"], r["hi"]), (-2, -2, -2))

    def test_public_input_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture"
            path.write_bytes(b"abc")
            expected = hashlib.sha1(b"blob 3\x00abc").hexdigest()
            verify_blob(path, expected)
            path.write_bytes(b"abd")
            with self.assertRaises(ValueError):
                verify_blob(path, expected)
