"""Recompute headline denominators with exact fractions, independently of bootstrap code."""

import unittest
from fractions import Fraction
from pathlib import Path

from study.evaluate import METRICS
from study.report import load
from study.seal import unpack


class PublishedEstimates(unittest.TestCase):
    def test_paired_control_differences_have_the_correct_direction(self):
        folder = Path("evidence")
        scores = {
            (v["task"], v["intervention"], v["reader"], v["method"]): v
            for v in load(folder, "actions")
        }
        for r in load(folder, "paired"):
            prefix = (r["task"], r["intervention"], r["reader"])
            a = scores[(*prefix, r["method"])]
            b = scores[(*prefix, r["reference"])]
            self.assertEqual(a["n"], b["n"])
            if int(a["n"]) == 0:
                self.assertEqual(r["accuracy"], "")
                continue
            for metric, numerator in [
                ("coverage", "definite"),
                ("accuracy", "correct"),
                ("disagreement", "wrong_replay"),
            ]:
                diff = Fraction(int(a[numerator]) - int(b[numerator]), int(a["n"]))
                self.assertAlmostEqual(float(diff), float(r[metric]), delta=5.1e-9)

    def test_secondary_contrasts_use_their_own_denominators(self):
        folder = Path("evidence")
        scores = {
            (v["task"], v["method"]): {k: int(v[k]) for k in METRICS}
            for v in load(folder, "actions")
            if v["reader"] == "first" and v["intervention"] == "random"
        }
        for row in load(folder, "diagnostics"):
            main = scores[row["task"], "fresh"]
            baseline = scores[row["task"], row["reference"]]
            values = main["useful"] - baseline["useful"]
            declines = baseline["false_recall"] - main["false_recall"]
            self.assertEqual(values + declines, main["correct"] - baseline["correct"])
            num, den = {
                "accuracy": (values + declines, main["n"]),
                "useful_recall": (values, main["nonempty"]),
                "true_decline_rate": (declines, main["empty_target"]),
                "value_contribution": (values, main["n"]),
                "decline_contribution": (declines, main["n"]),
            }[row["metric"]]
            self.assertEqual((int(row["difference"]), int(row["denominator"])), (num, den))
            if den:
                self.assertAlmostEqual(float(row["rate"]), num / den, delta=5.1e-9)
            else:
                self.assertEqual(row["rate"], "")
                self.assertEqual(int(row["rate_valid_draws"]), 0)

    def test_reader_pairs_exclude_enriched_cases_and_preserve_order(self):
        folder = Path("evidence")
        top = unpack(folder / "reader-pairs.json.gz")["rows"]
        reader = unpack(folder / "reader.json.gz")["records"]
        idx = METRICS.index("correct")
        totals = {}
        count = 0
        for deterministic, neural in zip(top, reader, strict=True):
            task = neural["task"]
            self.assertEqual(deterministic["key"], [task, neural["history"], 11])
            matched = [r for r in neural["records"] if not r["extra"]]
            self.assertEqual([r["ordinal"] for r in matched], list(range(4)))
            table = totals.setdefault(task, {})
            for numeric, r in zip(deterministic["top"], matched, strict=True):
                count += 1
                for name, k, bit in zip(
                    ("prior", "full", "partial"),
                    ("supervised", "fresh", "consistent"),
                    numeric,
                    strict=True,
                ):
                    self.assertIn(bit, (0, 1))
                    for measure, value in [
                        ("top_" + name, bit),
                        ("qwen_" + name, r["scores"][k][idx]),
                    ]:
                        table[measure] = table.get(measure, 0) + value
        self.assertEqual(count, 588)
        for d in totals.values():
            for key in ("top", "qwen"):
                d[key + "_gain"] = d[key + "_full"] - d[key + "_prior"]
            d["reader_change"] = d["qwen_full"] - d["top_full"]
            d["gain_change"] = d["qwen_gain"] - d["top_gain"]
        for row in load(folder, "reader-pairs"):
            diff = totals[row["task"]].pop(row["measure"])
            self.assertEqual(diff, int(row["total"]))
            self.assertAlmostEqual(float(row["rate"]), diff / int(row["queries"]), delta=5.1e-9)
        self.assertFalse(any(totals.values()))

    def test_account_balancing_and_certificate_counts(self):
        folder = Path("evidence")
        cases = unpack(folder / "retail-score.json.gz")["records"]
        trained = unpack(folder / "retail-adapt.json.gz")["records"]
        rates = {v["metric"]: v for v in load(folder, "retail")}
        actual = {}
        count = 0
        for trial, result in zip(trained, cases, strict=True):
            self.assertEqual(trial["ordinal"], result["ordinal"])
            if not result["n"]:
                self.assertFalse(result["cases"])
                continue
            count += 1
            denom = len(trial["cases"]) * result["n"]

            def add(name, n):
                actual[name] = actual.get(name, 0) + Fraction(n, denom)

            for fit, scored in zip(trial["cases"], result["cases"], strict=True):
                self.assertEqual(fit["day"], scored["day"])
                scores = {
                    k: dict(zip(METRICS, x, strict=True)) for k, x in scored["scores"].items()
                }
                for method, values in scores.items():
                    self.assertEqual(values["n"], result["n"])
                    add("accuracy_" + method, values["correct"])
                partial = scores["consistent"]
                self.assertEqual(partial["wrong_replay"], 0)
                add("known", partial["definite"])
                add("gain", partial["definite"] - scores["unique_policy"]["definite"])
                add("incorrect_value", partial["wrong_value"])
                for method, kind in (("cited", "citation"), ("tested", "tested")):
                    different = fit["policy"][method] != fit["policy"]["fresh"]
                    add(kind + "_policy_error", result["n"] * different)
                    add(kind + "_action_error", scores[method]["wrong_replay"])
                add("still_correct", partial["kept"])
                add("previously_available", partial["kept_base"])
                for name, n in scored["matched"].items():
                    add(name, n)
        self.assertGreater(count, 0)
        for k, n in actual.items():
            self.assertEqual(int(rates[k]["accounts"]), count)
            self.assertAlmostEqual(float(rates[k]["mean"]), float(n / count), delta=5.1e-9)
        for key, num, base in [
            ("retention", "still_correct", "previously_available"),
            ("certified_retention", "certified_kept", "certified_base"),
            ("item_retention", "item_kept", "item_base"),
        ]:
            if actual[base]:
                self.assertAlmostEqual(
                    float(rates[key]["mean"]), float(actual[num] / actual[base]), delta=5.1e-9
                )
            else:
                self.assertNotIn(key, rates)
