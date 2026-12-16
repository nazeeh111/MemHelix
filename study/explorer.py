"""Generate one portable, aggregate-only report with no network dependencies."""

import argparse
import json
from pathlib import Path

from .analysis import TASK_NAMES
from .check import ROOT
from .report import load

COLUMNS = (
    "n",
    "correct",
    "definite",
    "declined",
    "ambiguous",
    "useful",
    "emitted",
    "wrong_value",
    "wrong_replay",
    "no_source",
    "kept_base",
    "kept",
    "accuracy_lo",
    "accuracy_hi",
    "coverage_lo",
    "coverage_hi",
    "empty_target",
    "false_recall",
)


def build(folder):
    folder = Path(folder)
    numbers = {}
    for r in load(folder, "actions"):
        if r["reader"] == "qwen_enriched":
            continue
        key = "/".join(r[k] for k in ("task", "intervention", "reader", "method"))
        numbers[key] = {field: float(r[field]) if r[field] else None for field in COLUMNS}
    contrasts = {}
    for r in load(folder, "paired"):
        if r["reader"] == "qwen_enriched" or r["method"] != "fresh":
            continue
        key = "/".join(r[k] for k in ("task", "intervention", "reader", "reference"))
        contrasts[key] = [
            float(r["accuracy" + suffix])
            for suffix in ("", "_lo", "_hi", "_seed_min", "_seed_max")
        ]
    policies = {}
    for r in load(folder, "controllers"):
        if r["metric"] in (
            "retain_diff",
            "cited_diff",
            "tested_diff",
            "direct_diff",
            "ambiguous",
            "nonempty",
        ):
            key = "/".join(r[k] for k in ("task", "intervention", "metric"))
            policies[key] = [int(float(r["total"])), int(r["n"])]
    acquisition = {
        "/".join(r[k] for k in ("task", "intervention", "method", "budget")): float(r["spent"])
        for r in load(folder, "acquisition")
    }
    clock = {}
    for r in load(folder, "resources"):
        if (
            r["phase"] == "repair"
            and r["unit"] == "cpu_ms"
            and r["metric"] in ("query", "lists", "fresh", "suffix")
        ):
            clock["/".join(r[k] for k in ("task", "intervention", "metric"))] = float(r["mean"])
    data = dict(
        names=TASK_NAMES,
        numbers=numbers,
        contrasts=contrasts,
        policies=policies,
        acquisition=acquisition,
        clock=clock,
        digest=json.loads((folder / "verification.json").read_bytes())["artifacts"]["adapt"][
            "logical"
        ],
    )
    package = Path(__file__).parent
    template = (package / "explorer.html").read_text()
    js = (package / "explorer.mjs").read_text()
    if template.count("DATA:HERE") != 1 or template.count("FUNCTIONS:HERE") != 1:
        raise ValueError("invalid explorer template")
    payload = json.dumps(
        data, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    if "<" in payload or ">" in payload:
        raise ValueError("unexpected markup in numeric table")
    return template.replace("DATA:HERE", payload).replace("FUNCTIONS:HERE", js)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=ROOT)
    p.add_argument("--output", type=Path, default=Path("downloads/evaluation.html"))
    args = p.parse_args()
    args.output.write_text(build(args.folder), encoding="utf8")
