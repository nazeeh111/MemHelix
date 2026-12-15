import unittest

import numpy as np

from study.analysis import Bootstrap, aggregate_reader, paired, summarize_actions
from study.check import check_values
from study.evaluate import METRICS, metrics


class Analysis(unittest.TestCase):
    def test_three_kinds_of_silence(self):
        rows = {
            "fresh": metrics("", "", "", "blue", {"blue"}, False),
            "defer": metrics(None, "", "", "blue", {"blue"}, False),
            "invalid": metrics("green", "", "", "blue", {"blue"}, False),
            "wrong": metrics("blue", "", "", "blue", {"blue"}, False),
        }
        records = {k: dict(zip(METRICS, v)) for k, v in rows.items()}
        self.assertTrue(records["fresh"]["correct"])
        self.assertTrue(records["defer"]["ambiguous"])
        self.assertFalse(records["defer"]["correct"])
        self.assertTrue(records["invalid"]["no_source"])
        self.assertFalse(records["wrong"]["no_source"])
        self.assertTrue(records["wrong"]["false_recall"])
        self.assertTrue(records["wrong"]["wrong_replay"])
        with self.assertRaises(ValueError):
            check_values({k: list(map(int, v)) for k, v in rows.items()}, 1)

    def test_weight_pairs_and_conditional_denominators(self):
        b = Bootstrap("clinc", draws=170)
        self.assertEqual(b.w.shape, (170, 200))
        self.assertTrue(np.all(b.w.sum(1) == 200))
        x = b.w.reshape(170, 10, 4, 5)
        self.assertTrue(np.all(x == x[:, :, :1, :]))
        # A constant paired contrast and one empty conditional stratum.
        values = b.compute(
            np.column_stack([np.ones(200), np.zeros(200)]), np.tile([2, 0], (200, 1))
        )
        self.assertEqual(values[0], (0.5, 0.5, 0.5, 0.5, 0.5, 170))
        self.assertEqual(values[1], ("", "", "", "", "", 0))

    def test_transfer_rows_and_sign_of_difference(self):
        def trial(y):
            return list(map(int, metrics(y, "red", "red", "blue", {"blue", "red"}, True)))

        records = [
            {
                "records": [
                    {
                        "scores": {"supervised": trial("blue"), "fresh": trial("red")},
                        "extra": False,
                    }
                ]
            }
            for _ in range(35)
        ]
        boot = Bootstrap("bank", seeds=1, draws=50)
        main = aggregate_reader(records, False)
        rows = paired(boot, main, "random", "qwen")
        self.assertEqual(rows[0]["accuracy"], 1)
        self.assertEqual(rows[0]["reference"], "supervised")
        summary = summarize_actions(boot, main, "random", "qwen")
        self.assertEqual(summary[1]["loss_vs_replay"], 1)
        self.assertEqual(summary[0]["retention"], "")
        empty = summarize_actions(boot, aggregate_reader(records, True), "random", "qwen_enriched")
        self.assertEqual(empty[0]["accuracy"], "")
