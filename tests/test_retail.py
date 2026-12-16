"""Exercise both calendar partitions with invented transactions only."""

import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from memhelix.evolution.index import Evidence, Index, Question
from study import retail, retail_report, seal
from study import retail_data as data


def example(day, sku="22012", units=3, invoice=991002, user=11111, name="leaf cup"):
    stamp = datetime.fromordinal(day.toordinal()) + timedelta(hours=15)
    return (invoice, sku, name, units, stamp, 7.0, user, "unused")


def samples(first, n):
    return [
        example(
            first + timedelta(days=j),
            sku=f"{22000 + i:05d}",
            units=1 + (j + i) % 4,
            name=["cup for desk", "desk leaf cup", "leaf bowl", "teapot"][i],
        )
        for j in range(n)
        for i in range(4)
    ]


class Baskets(unittest.TestCase):
    def test_cleaning_and_separation(self):
        d = data.FIRST
        rows = [
            example(d),
            example(d),
            example(d, invoice=991003, units=2),
            example(d, invoice="C991001"),
            example(d, sku="POST"),
            example(d, units=-4),
            example(d, user=None),
            example(data.CUT),
            example(data.LATER, units=702),
        ]
        earlier = data.baskets(rows, d, data.CUT)
        self.assertEqual(earlier, {11111: {d.toordinal(): {"22012": ("leaf cup", 5)}}})
        self.assertEqual(data.baskets(rows, data.LATER, data.LAST, set()), {})
        self.assertEqual(len(data.baskets(rows, data.LATER, data.LAST, {11111})), 1)
        self.assertEqual(data.cohort(earlier), [])
        with self.assertRaises(ValueError):
            data.future(earlier[11111])

    def test_first_description_precedes_later_order_even_with_shuffled_duplicates(self):
        day = data.FIRST
        morning = example(day, name="zinc cup")
        evening = list(example(day, name="aluminium cup", units=2, invoice=992003))
        evening[4] += timedelta(hours=2)
        duplicate = evening.copy()
        duplicate[0], duplicate[3] = morning[0], morning[3]
        for rows in ([morning, evening, duplicate], [duplicate, evening, morning]):
            items = data.baskets(rows, day, data.CUT)[11111][day.toordinal()]
            self.assertEqual(items["22012"], ("zinc cup", 5))

    def test_cites_the_actual_option_at_the_original_time(self):
        live = Index([Evidence("a", 1, "green", "6"), Evidence("b", 3, "blue", "4")])
        q = Question("q", 3, "item")
        for v, ids in [("6", []), ("4", ["a"]), ("6", ["missing"]), ("4", ["b"]), ("", ["a"])]:
            with self.assertRaises(ValueError):
                retail.check_sources({"options": [{"value": v, "sources": ids}]}, live, q)
        retail.check_sources(
            {"options": [{"value": "6", "sources": ["a"]}, {"value": "", "sources": []}]}, live, q
        )

    def test_retention_distinguishes_previously_disputed_answers(self):
        raw = [example(data.FIRST + timedelta(days=k), units=3) for k in range(6)]
        earlier = data.baskets(raw, data.FIRST, data.CUT)[11111]
        h = data.prefix(earlier)
        fitted = retail.adapt(h)
        held = data.future(data.baskets([example(data.LATER)], data.LATER, data.LAST)[11111])
        for case in fitted["cases"]:
            case["policy"]["retain"] = "00000000"
        fitted["before"] = ["00000000", "88888888"]
        scored = retail.score(h, held, fitted)
        for record in scored["cases"]:
            counts = dict(zip(retail.METRICS, record["scores"]["consistent"], strict=True))
            self.assertEqual(counts["kept_base"], 1)
            self.assertEqual(record["matched"]["certified_base"], 0)
        fitted["before"] = ["00000000"]
        other = data.future(
            data.baskets([example(data.LATER, sku="22015")], data.LATER, data.LAST)[11111]
        )
        record = retail.score(h, other, fitted)["cases"][0]
        self.assertEqual(record["matched"]["certified_base"], 1)
        self.assertEqual(record["matched"]["item_base"], 0)

    def test_item_quantity_is_not_a_selection_feature(self):
        a = {str(i): ("constant", i) for i in range(120)}
        b = {str(i): ("constant", 3 * i) for i in reversed(range(120))}
        self.assertEqual(
            [t for t, _ in data.sampled(4, a, 12)], [t for t, _ in data.sampled(4, b, 12)]
        )

    def test_chronology_and_replay(self):
        days = data.baskets(samples(data.FIRST, 10), data.FIRST, data.CUT)
        hist = data.prefix(days[11111])
        self.assertEqual(len(hist.rounds), 3)
        self.assertEqual(len(hist.sources), 12)
        log, labels = retail.ledger(hist)
        first_fit = hist.rounds[0][0][0]
        second_fit = hist.rounds[1][0][0]
        for i, (fit, gate) in enumerate(hist.rounds):
            self.assertLess(fit[-1].q.at + 1, gate[0].q.at)
            self.assertTrue(all(t.q.uid not in labels for t in fit))
            for t in fit + gate:
                obs = log.observations[t.q.uid]
                for hits in obs.hits:
                    for uid in hits:
                        self.assertLess(log.index.sources[uid].at, t.q.at)
        dead = retail.retirement(hist, 0)
        log.retract(dead)
        self.assertTrue(log.validate())
        self.assertEqual(set(log.observations[first_fit.q.uid].choices), {""})
        self.assertGreater(len(set(log.observations[second_fit.q.uid].choices)), 1)
        later = data.baskets(samples(data.LATER, 7), data.LATER, data.LAST)[11111]
        held = data.future(later)
        frozen = retail.adapt(hist)
        snapshot = seal.digest(frozen)
        tested = retail.score(hist, held, frozen)
        self.assertEqual(seal.digest(frozen), snapshot)
        self.assertEqual(tested["n"], 12)
        self.assertEqual(tested["days"], 3)
        none = retail.score(hist, (), frozen)
        self.assertEqual(none["cases"], [])
        info, rows = retail_report.per_account([frozen, frozen], [tested, none])
        self.assertEqual(info["returning"], 1)
        self.assertEqual(info["contradictions"], 0)
        self.assertEqual(info["repeated_decisions"], 36)
        self.assertEqual(len(rows), 1)
        for result in retail_report.intervals(rows):
            self.assertEqual(result["lo"], result["hi"])
        self.assertNotIn("leaf", json.dumps([frozen, tested]))
        self.assertNotIn("desk", json.dumps([frozen, tested]))

    def test_default_falls_back_to_previously_observed_units(self):
        idx = Index(
            [
                Evidence("a", 1, "sku44 sage", "6"),
                Evidence("b", 3, "sku45 leaf", "4"),
                Evidence("c", 4, "sku45 leaf", "4"),
                Evidence("f", 9, "sku44 leaf", "2"),
            ]
        )
        self.assertEqual(retail.default(idx, Question("q", 9, "sku44 leaf")), "6")
        self.assertEqual(retail.default(idx, Question("q", 9, "sku46 ink")), "4")

    def test_no_test_loading_without_valid_archive(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(retail, "contract", return_value="f"),
            patch.object(data, "load") as loader,
        ):
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                retail.run("score", "unused", root, 1)
            seal.pack(
                {"phase": "adapt", "records": [], "freeze": "f"}, root / "retail-adapt.json.gz"
            )
            with self.assertRaises(ValueError):
                retail.run("score", "unused", root, 1)
            loader.assert_not_called()
