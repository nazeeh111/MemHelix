"""Keep the validation ablation paired, including the time boundary and denominators."""

import unittest
from dataclasses import replace
from fractions import Fraction

import numpy as np

from memhelix.evolution.gates import Ballot, Rule, table
from memhelix.evolution.index import Evidence, Index, Question
from study.data import Trial
from study.gate_control import always, score
from study.gate_report import account, estimates, validate_path
from study.streams import singleton


class GateControl(unittest.TestCase):
    def test_edit_budget_and_future_feedback(self):
        rule = Rule(((0, 0),) * 4, edits=2)
        first = np.array([[0, 1]] * 4)
        last = np.zeros_like(first)
        # The unrestricted pooled optimizer could change all four routes in the first step.
        self.assertEqual(always(rule, [first, last]), ["0000", "1100", "1111"])
        np.testing.assert_array_equal(first, np.array([[0, 1]] * 4))
        last[:, 0] = 10
        self.assertEqual(always(rule, [first, last]), ["0000", "1100", "0000"])

    def test_only_the_validated_path_responds_to_gate_labels(self):
        rule = Rule(((1, 0),))
        fit = Ballot("fit", 0, "fit", 0, ("old", "new"), "new")
        gate = replace(fit, uid="check", split="gate")
        for label in ("new", "old", "neither"):
            t = table(rule, 1, [fit, replace(gate, known=label)])
            self.assertEqual(always(rule, t.returns), ["0", "1"])
            self.assertEqual(singleton(t.solve()), (int(label == "new"),))

    def test_score_reuses_the_same_live_retrieval_and_counts_declines(self):
        index = Index(
            [
                Evidence("a", 2, "blue", "blue", "s"),
                Evidence("b", 5, "red", "red", "s"),
                Evidence("c", 9, "green", "green", "s"),
            ]
        )
        earlier = Trial(Question("1", 4, "draft", "s"), "blue")
        later = Trial(Question("2", 7, "draft", "s"), "")
        recorded = {"policy": {"fresh": "4" * 8, "one_pass": "7" * 8, "unvalidated": "8" * 8}}
        result = score(index, [earlier, later], recorded, {"always": ["8" * 8]})
        self.assertEqual(result["scores"]["fresh"]["useful"], 1)
        self.assertEqual(result["scores"]["fresh"]["false_recall"], 1)
        self.assertEqual(result["scores"]["always"]["declined"], 2)
        nums, den = account([result], "sequential")
        self.assertEqual(nums, (1, 1, 0, 1, 1, 2, -2))
        self.assertEqual(den, (2, 2, 2, 1, 1, 2, 2))

    def test_dated_account_means_and_path_budget(self):
        trials = [((1,), (2,)), ((12,), (12,)), ((2,), (6,))]
        got = estimates("dated", trials)[0][0]
        self.assertAlmostEqual(got, float((Fraction(1, 2) + 1 + Fraction(1, 3)) / 3))
        policy = {"supervised": "0" * 8, "fresh": "0" * 8}
        base = [{"policy": policy}] * 2
        path = {"validated": ["0" * 8] * 3, "always": ["0" * 8, "1" * 8, "1" * 8]}
        with self.assertRaisesRegex(ValueError, "edit budget"):
            validate_path(("dated", 0, 0), base, [path] * 2)
