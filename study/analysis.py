"""Paired, cluster-aware descriptive intervals and auditable outcome counts.

Each row is one history/seed, never a single treatment as an independent user.
Intent cohorts from the same label group form one resampling cluster.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from .adapt import METHODS, TARGETED
from .data import GROUPS, PENDING, SEEDS, N
from .evaluate import BUDGETS, METRICS, READERS
from .streams import SCENARIOS

DRAWS = 5000
TASK_NAMES = {"clinc": "CLINC150", "bank": "BANKING77", "sgd": "SGD", "studio": "Print orders"}


def write_csv(path, rows):
    with Path(path).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def counts(n, seed, draws):
    rng = np.random.Generator(np.random.PCG64(seed))
    choices = rng.integers(n, size=(draws, n))
    hits = np.zeros((draws, n), dtype=float)
    np.add.at(hits, (np.arange(draws)[:, None], choices), 1)
    return hits


def ratio(a, b):
    return np.divide(a, b, out=np.full_like(a, np.nan, dtype=float), where=b > 0)


def scalar(x):
    return round(float(x), 8) if np.isfinite(x) else ""


class Bootstrap:
    def __init__(self, task, seeds=len(SEEDS), draws=DRAWS):
        self.task = task
        self.groups, self.overlap = GROUPS.get(task, (N[task], 1))
        self.seeds = seeds
        self.draws = draws
        clusters = counts(self.groups, 28703 + list(N).index(task), draws)
        draws_seed = counts(seeds, 731923, draws)
        # Expand label-group multiplicity back onto its complete cohorts.
        repeated = np.repeat(clusters, self.overlap, axis=1)
        self.w = (repeated[:, :, None] * draws_seed[:, None, :]).reshape(draws, -1)

    def compute(self, numbers, denominators):
        num = np.array(numbers, dtype=float)
        den = np.broadcast_to(np.asarray(denominators, dtype=float), num.shape)
        if num.ndim != 2 or num.shape[0] != self.w.shape[1]:
            raise ValueError("one row per paired history and seed is required")
        pt = ratio(num.sum(0), den.sum(0))
        orig = num.reshape(-1, self.seeds, num.shape[1])
        base = den.reshape(orig.shape)
        by_seed = ratio(orig.sum(0), base.sum(0))
        resampled = ratio(self.w @ num, self.w @ den)
        results = []
        for i, mean in enumerate(pt):
            valid = resampled[:, i]
            valid = valid[np.isfinite(valid)]
            seeds = by_seed[:, i]
            seeds = seeds[np.isfinite(seeds)]
            low, high = np.quantile(valid, [0.025, 0.975]) if len(valid) else (np.nan, np.nan)
            results.append(
                (
                    scalar(mean),
                    scalar(low),
                    scalar(high),
                    scalar(min(seeds)) if len(seeds) else "",
                    scalar(max(seeds)) if len(seeds) else "",
                    len(valid),
                )
            )
        return results


def interval(prefix, estimate):
    return {
        prefix + suffix: k
        for suffix, k in zip(
            ("", "_lo", "_hi", "_seed_min", "_seed_max", "_valid_draws"), estimate, strict=True
        )
    }


def one(x, y):
    return scalar(x / y) if y else ""


def cells(data, task):
    return [v for v in data["records"] if v["task"] == task]


def vector(raw, metric):
    return raw[..., METRICS.index(metric)]


def summarize_actions(boot, arrays, case, reader):
    models = sorted(arrays[0])
    raw = np.array([[v[k] for k in models] for v in arrays], dtype=np.int64)
    scores = {}
    for key, numerator, denominator in [
        ("accuracy", "correct", "n"),
        ("coverage", "definite", "n"),
        ("loss_vs_replay", "fresh_gain", "n"),
        ("disagreement", "wrong_replay", "n"),
        ("retention", "kept", "kept_base"),
        ("useful_recall", "useful", "nonempty"),
    ]:
        scores[key] = boot.compute(vector(raw, numerator), vector(raw, denominator))
    totals = raw.sum(axis=0)
    rows = []
    for j, k in enumerate(models):
        c = dict(zip(METRICS, map(int, totals[j]), strict=True))
        row = dict(task=boot.task, intervention=case, reader=reader, method=k, **c)
        for field, values in scores.items():
            row.update(interval(field, values[j]))
        row.update(
            precision=one(c["useful"], c["emitted"]),
            false_recall_rate=one(c["false_recall"], c["empty_target"]),
            conflict_accuracy=one(c["conflict_correct"], c["conflict"]),
            accuracy_given_evidence=one(c["available_correct"], c["available"]),
            unsupported_rate=one(c["no_source"], c["emitted"]),
            among_identified=one(c["correct"], c["definite"]),
        )
        rows.append(row)
    return rows


def paired(boot, arrays, case, reader):
    pairs = [
        ("consistent", "unique_policy"),
        ("fresh", "supervised"),
        ("fresh", "retain"),
        ("fresh", "one_pass"),
        ("fresh", "fixed_proposer"),
        ("fresh", "fixed_harness"),
        ("fresh", "cited"),
        ("fresh", "tested"),
        ("fresh", "ridge"),
        ("fresh", "bm25"),
        ("consistent", "cautious"),
        ("consistent", "optimistic"),
        ("quarter", "consistent"),
    ]
    for b in BUDGETS:
        for k in METHODS:
            if k != "uniform":
                pairs.append((f"{k}_{b}", f"uniform_{b}"))
        pairs.extend([(f"terminal_{b}", f"disagreement_{b}"), (f"terminal_{b}", f"one_step_{b}")])
    pairs = [(x, y) for x, y in pairs if x in arrays[0] and y in arrays[0]]
    lhs = np.asarray([[v[x] for x, y in pairs] for v in arrays])
    rhs = np.asarray([[v[y] for x, y in pairs] for v in arrays])
    rows = [
        dict(task=boot.task, intervention=case, reader=reader, method=x, reference=y)
        for x, y in pairs
    ]
    for metric, name in (
        ("definite", "coverage"),
        ("correct", "accuracy"),
        ("wrong_replay", "disagreement"),
    ):
        estimates = boot.compute(vector(lhs, metric) - vector(rhs, metric), vector(lhs, "n"))
        for row, result in zip(rows, estimates):
            row.update(interval(name, result))
    return rows


def controller(boot, rows, case):
    stats = []
    methods = [
        "retain",
        "direct",
        "cited",
        "tested",
        "supervised",
        "fixed_proposer",
        "one_pass",
        "unvalidated",
        "fixed_harness",
        "optimistic",
        "cautious",
    ]
    for v in rows:
        policies = v["policy"]
        item = {name + "_diff": int(policies[name] != policies["fresh"]) for name in methods}
        item.update(
            acted=int(v["promoted"] > 0),
            promotions=v["promoted"],
            removed=len(v["removed"]),
            nonempty=int(bool(v["removed"])),
            labels_removed=v["work"]["lists"]["direct_lessons"],
            possible=len(v["possible"]),
            unknown=v["unknown"],
            ambiguous=int(len(v["possible"]) > 1),
            before_ambiguous=int(len(v["before"]) > 1),
            new_ambiguity=int(len(v["before"]) == 1 and len(v["possible"]) > 1),
            quarter_ambiguous=int(len(v["quarter"]) > 1),
            revealed=v["revealed"],
            dag_nodes=v["nodes"],
            fixed=v["dependence"]["fixed"],
            pivotal=v["dependence"]["pivotal"],
            raw_disagreement=v["dependence"]["all_disagree"],
            uncertain_disagreement=v["dependence"]["comparisons"],
            one_query=int(bool(v["pending"]["ambiguous"])),
            pending=v["pending"]["ambiguous"] / PENDING,
        )
        for k, record in v["shortcut"].items():
            for key in ("wrong_table", "wrong_path", "wrong_set", "excludes"):
                item[k + "_" + key] = int(record[key])
        for name, data in v["work"].items():
            item[name + "_lists"] = data["lists"]
            item[name + "_rows"] = data["refreshed_rows"]
        item["changed_states"] = v["work"]["lists"]["changed_states"]
        item["changed_choices"] = v["work"]["lists"]["changed_choices"]
        stats.append(item)
    keys = list(stats[0])
    x = np.asarray([[v[k] for k in keys] for v in stats])
    values = boot.compute(x, 1)
    return [
        dict(
            task=boot.task,
            intervention=case,
            metric=k,
            n=len(rows),
            total=scalar(x[:, i].sum()),
            **interval("mean", values[i]),
        )
        for i, k in enumerate(keys)
    ]


def acquired(boot, rows, case):
    methods = [(m, b) for b in BUDGETS for m in METHODS]
    output = [
        dict(task=boot.task, intervention=case, method=k, budget=b, n=len(rows))
        for k, b in methods
    ]
    for key in ("resolved", "spent", "remaining"):

        def get(v, name, b):
            steps = v["trajectory"][name]
            step = steps[min(b, len(steps) - 1)]
            return {
                "resolved": int(len(step["p"]) == 1),
                "spent": min(b, len(steps) - 1),
                "remaining": len(step["p"]),
            }[key]

        x = np.asarray([[get(v, m, b) for m, b in methods] for v in rows])
        values = boot.compute(x, 1)
        for row, value in zip(output, values):
            row.update(interval(key, value))
    return output


def targeted(boot, rows, case):
    q = [v["pending"] for v in rows]
    mask = np.array([[v["ambiguous"] > 0] for v in q])
    methods = (*TARGETED, "fixed", "comparisons", "pivotal", "lower", "upper", "exact")

    def count(v, k):
        if not v["ambiguous"]:
            return 0
        if k in TARGETED:
            return len(v[k])
        if k in ("lower", "upper", "exact"):
            return int(v["initial"]["worst" if k == "upper" else k])
        return int(v[k])

    x = np.asarray([[count(v, k) for k in methods] for v in q])
    values = boot.compute(x, mask)
    against = boot.compute(x - x[:, [methods.index("disagreement")]], mask)
    return [
        dict(
            task=boot.task,
            intervention=case,
            method=k,
            eligible=int(mask.sum()),
            **interval("mean", a),
            **interval("vs_disagreement", d),
        )
        for k, a, d in zip(methods, values, against, strict=True)
    ]


def structural(boot, rows, main, case):
    results = []
    for target in ("controller", "pending", "first"):
        group = [
            [r["controller"]]
            if target == "controller"
            else r["requests"][:1]
            if target == "first"
            else r["requests"]
            for r in rows
        ]
        n = np.array([[len(items)] for items in group])
        stats = {
            "fixed": lambda x: x["fixed"],
            "upper": lambda x: x["upper"],
            "lower": lambda x: x["lower"],
            "exact": lambda x: x["exact"],
            "tree": lambda x: x["read_once"],
            "strict": lambda x: x["upper"] < x["fixed"],
            "saved": lambda x: x["fixed"] - x["upper"],
            "degree": lambda x: x["degree"],
        }
        labels = list(stats)
        raw = [[sum(int(f(q)) for q in items) for f in stats.values()] for items in group]
        if target == "first":
            labels += ["used", "bounded_exact", "extra_exact", "vs_bounded", "vs_disagreement"]
            for record, g, s in zip(raw, rows, main, strict=True):
                if not g["requests"]:
                    record.extend([0] * 5)
                    continue
                p = s["pending"]
                exact = int(p["initial"]["exact"])
                used = len(g["asks"])
                record.extend(
                    [
                        used,
                        exact,
                        int(g["requests"][0]["exact"]) - exact,
                        used - len(p["minimax"]),
                        used - len(p["disagreement"]),
                    ]
                )
        raw = np.asarray(raw, dtype=float)
        values = boot.compute(raw, n)
        for i, (k, estimate) in enumerate(zip(labels, values, strict=True)):
            results.append(
                dict(
                    task=boot.task,
                    intervention=case,
                    target=target,
                    metric=k,
                    n=int(n.sum()),
                    total=scalar(raw[:, i].sum()),
                    **interval("mean", estimate),
                )
            )
    return results


def aggregate_reader(rows, extra):
    names = sorted(rows[0]["records"][0]["scores"])
    return [
        {
            k: np.sum(
                [record["scores"][k] for record in r["records"] if record["extra"] == extra],
                axis=0,
                dtype=int,
            ).tolist()
            if any(v["extra"] == extra for v in r["records"])
            else [0] * len(METRICS)
            for k in names
        }
        for r in rows
    ]


def reports(folder, a, s, b, c, draws=DRAWS):
    outputs = {
        name: []
        for name in ("controllers", "acquisition", "pending", "structure", "actions", "paired")
    }
    for task in N:
        boot = Bootstrap(task, draws=draws)
        single = Bootstrap(task, 1, draws=draws)
        for case in SCENARIOS:
            fit = [r["scenarios"][case] for r in cells(a, task)]
            score = [r["scenarios"][case] for r in cells(b, task)]
            support = [r["scenarios"][case] for r in cells(s, task)]
            first = [r["scenarios"][case] for r in cells(a, task) if r["seed"] == SEEDS[0]]
            outputs["controllers"] += controller(boot, fit, case)
            outputs["acquisition"] += acquired(boot, fit, case)
            outputs["pending"] += targeted(boot, fit, case)
            outputs["structure"] += structural(single, support, first, case)
            for reader in READERS:
                arrays = [row["scores"][reader] for row in score]
                outputs["actions"] += summarize_actions(boot, arrays, case, reader)
                outputs["paired"] += paired(boot, arrays, case, reader)
        for extra, name in [(False, "qwen"), (True, "qwen_enriched")]:
            arrays = aggregate_reader(cells(c, task), extra)
            outputs["actions"] += summarize_actions(single, arrays, "random", name)
            outputs["paired"] += paired(single, arrays, "random", name)
        print(task, "intervals complete", flush=True)
    for name, rows in outputs.items():
        write_csv(Path(folder) / (name + ".csv"), rows)
    return outputs
