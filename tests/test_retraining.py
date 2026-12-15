import unittest
from copy import deepcopy

from research.retraining import compare


class Retraining(unittest.TestCase):
    @staticmethod
    def entry():
        return {
            "service": {
                "11": {
                    "selected": {"recursive": "m1"},
                    "log": {
                        "trial": {
                            "parent": "m1",
                            "key": "m2",
                            "cost": {"cpu_s": 1},
                            "info": {"accepted": False, "safe": True, "trace": [0.5]},
                        }
                    },
                    "extra": {"process": {"cpu_s": 1, "wall_s": 2, "peak_rss_bytes": 100}},
                }
            }
        }

    def test_timing_variation_is_separate_from_retraining(self):
        first = self.entry()
        next_run = deepcopy(first)
        next_run["service"]["11"]["extra"]["process"]["cpu_s"] = 3
        next_run["service"]["11"]["log"]["trial"]["cost"]["cpu_s"] = 2
        report = compare(first, next_run)
        self.assertEqual(report["differences"], [])
        self.assertEqual(report["worker_totals"]["cpu_s"], 3)
        self.assertEqual(report["records"], compare(first, first)["records"])

    def test_rejection_does_not_hide_candidate_or_diagnostic_drift(self):
        first = self.entry()
        repeat = deepcopy(first)
        trial = repeat["service"]["11"]["log"]["trial"]
        trial["info"]["trace"][0] = 0.8
        result = compare(first, repeat)
        self.assertTrue(result["all_selections_matched"])
        self.assertEqual(result["differences"][0]["fields"], ["record"])
        trial["key"] = "other"
        trial["info"]["accepted"] = True
        self.assertEqual(
            compare(first, repeat)["differences"][0]["fields"],
            ["weights", "decision", "record"],
        )

    def test_missing_stage_is_a_failure(self):
        first = self.entry()
        repeat = deepcopy(first)
        repeat["service"]["11"]["log"].clear()
        with self.assertRaisesRegex(ValueError, "stage set"):
            compare(first, repeat)
