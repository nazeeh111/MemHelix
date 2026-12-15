"""Resource accounting. Elapsed phase time and summed worker time are distinct."""

import json
from pathlib import Path

import numpy as np

from .analysis import cells, write_csv
from .data import N
from .streams import SCENARIOS


def rounded(x):
    return round(float(x), 7)


def summary(items):
    x = np.array(list(items), dtype=float)
    if not x.size:
        return {"n": 0, "mean": 0, "median": 0, "p95": 0, "p99": 0, "total": 0, "maximum": 0}
    median, p95, p99 = np.percentile(x, [50, 95, 99])
    return dict(
        n=len(x),
        mean=rounded(x.mean()),
        median=rounded(median),
        p95=rounded(p95),
        p99=rounded(p99),
        total=rounded(x.sum()),
        maximum=rounded(x.max()),
    )


def resources(folder, a, s, b, c):
    folder = Path(folder)
    by_task = []

    def add(task, case, phase, metric, unit, values):
        by_task.append(
            dict(
                task=task,
                intervention=case,
                phase=phase,
                metric=metric,
                unit=unit,
                **summary(values),
            )
        )

    def timings(task, case, phase, entries):
        for name in sorted(entries[0]["clock"]):
            rows = [v["clock"][name] for v in entries if name in v["clock"]]
            if name == "latency":
                for i, unit in enumerate(("cpu_us", "wall_us")):
                    add(
                        task,
                        case,
                        phase,
                        "serve_per_query",
                        unit,
                        (q[i] / 1000 for batch in rows for q in batch),
                    )
            else:
                for i, unit in enumerate(("cpu_ms", "wall_ms")):
                    add(task, case, phase, name, unit, (v[i] / (1e6 * v[2]) for v in rows))
        if "storage" in entries[0]:
            for name in sorted(entries[0]["storage"]):
                add(task, case, phase, name, "bytes", (v["storage"][name] for v in entries))

    phases = {}
    for name, block in [("adapt", a), ("structure", s), ("score", b), ("reader", c)]:
        rows = block["records"]
        phases[name] = dict(
            **block["cost"],
            summed_job_cpu_s=rounded(sum(v["runtime"]["cpu"] for v in rows)),
            summed_job_wall_s=rounded(sum(v["runtime"]["wall"] for v in rows)),
            max_job_process_rss_bytes=max((v["runtime"].get("peak", 0) for v in rows), default=0),
        )
    calls = [q for row in c["records"] for answer in row["records"] for q in answer["calls"]]
    phases["reader"].update(
        inference_calls=len(calls),
        prompt_tokens=sum(x[2] for x in calls),
        child_inference_cpu_s=rounded(sum(x[4] for x in calls)),
        child_inference_wall_s=rounded(sum(x[3] for x in calls)),
        child_load_cpu_s=rounded(sum(r["runtime"]["load_cpu"] for r in c["records"])),
        child_load_wall_s=rounded(sum(r["runtime"]["load"] for r in c["records"])),
        child_peak_rss_bytes=max(r["runtime"]["reader_peak"] for r in c["records"]),
    )
    for task in N:
        fit = cells(a, task)
        labels = cells(s, task)
        test = cells(b, task)
        readers = cells(c, task)
        timings(task, "before", "adapt", fit)
        timings(task, "before", "score", test)
        for case in SCENARIOS:
            base = [v["scenarios"][case] for v in fit]
            scored = [v["scenarios"][case] for v in test]
            timed = [v["scenarios"][case] for v in labels]
            # Not every projection has an ambiguous pending request.
            timed.sort(key=lambda q: -len(q["clock"]))
            timings(task, case, "repair", base)
            timings(task, case, "score", scored)
            timings(task, case, "structure", timed)
            for name in ("compiled", "reused", "removed", "fields"):
                add(task, case, "score", name, "items", (v["migration"][name] for v in scored))
            for name, control in (("lists", "fresh"), ("lists", "query"), ("lists", "suffix")):
                for i, unit in enumerate(("cpu_ms", "wall_ms")):
                    add(
                        task,
                        case,
                        "repair",
                        f"{name}_minus_{control}",
                        unit,
                        ((v["clock"][name][i] - v["clock"][control][i]) / 1e6 for v in base),
                    )
        for extra, case in [(False, "random"), (True, "enriched")]:
            choices = [x for r in readers for x in r["records"] if x["extra"] == extra]
            add(
                task,
                case,
                "reader",
                "calls_per_query",
                "calls",
                (len(v["calls"]) for v in choices),
            )
            for name, i, unit in (
                ("tokens", 2, "tokens"),
                ("model", 3, "wall_s"),
                ("model", 4, "cpu_s"),
            ):
                add(task, case, "reader", name, unit, (x[i] for v in choices for x in v["calls"]))
    write_csv(folder / "resources.csv", by_task)
    (folder / "phases.json").write_text(json.dumps(phases, indent=2, sort_keys=True) + "\n")
    return phases, by_task
