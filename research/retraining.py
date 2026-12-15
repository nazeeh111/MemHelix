"""Compare an independently regenerated fit directory with the released training ledger."""

from __future__ import annotations

import argparse
from pathlib import Path

from memhelix.policy import digest

from .contract import RUN
from .freeze import TRAINING, collect, unpack, verify
from .prepare import save


def stage_fields(entry):
    """Retain both the full training record and the policy/decision fields for diagnosis."""
    core = {k: v for k, v in entry.items() if k != "cost"}
    info = entry["info"]
    return {
        "weights": entry["key"],
        "parent": entry["parent"],
        "decision": {key: info[key] for key in ("patch", "accepted", "safe") if key in info},
        "record": digest(core),
    }


def compare(expected, observed):
    if expected.keys() != observed.keys():
        raise ValueError("different training tracks")
    rows, differences, costs = [], [], []
    for track, reference in sorted(expected.items()):
        if reference.keys() != observed[track].keys():
            raise ValueError("different seed lists")
        for seed in sorted(reference, key=int):
            original, repeat = reference[seed], observed[track][seed]
            before, after = original["log"], repeat["log"]
            if before.keys() != after.keys():
                raise ValueError(f"stage set changed in {track} seed {seed}")
            for name in sorted(before):
                a, b = stage_fields(before[name]), stage_fields(after[name])
                changed = [field for field in a if a[field] != b[field]]
                if changed:
                    differences.append(
                        {"track": track, "seed": int(seed), "stage": name, "fields": changed}
                    )
            rows.append(
                {
                    "track": track,
                    "seed": int(seed),
                    "stages": len(after),
                    "selection_matched": original["selected"] == repeat["selected"],
                    "stages_digest": digest({k: stage_fields(v) for k, v in after.items()}),
                }
            )
            costs.extend(v for k, v in repeat["extra"].items() if k.endswith("process"))
    return {
        "records": rows,
        "differences": differences,
        "stages": sum(r["stages"] for r in rows),
        "all_selections_matched": all(r["selection_matched"] for r in rows),
        "worker_totals": {
            "processes": len(costs),
            "cpu_s": sum(c["cpu_s"] for c in costs),
            "wall_s": sum(c["wall_s"] for c in costs),
            "peak_rss_bytes": max(c["peak_rss_bytes"] for c in costs),
        },
    }


def check(run):
    frozen, weights = verify()
    rebuilt, logs, selected, _, inputs = collect(run)
    if inputs != frozen["spec"]["fit"]:
        raise ValueError("fit inputs differ")
    result = compare(unpack(TRAINING), logs)
    result.update(
        freeze=frozen["digest"],
        unique_checkpoints=len(rebuilt),
        checkpoints_matched=set(weights) == set(rebuilt),
        selected_maps_matched=selected == frozen["spec"]["selected"],
    )
    return result


def matched(report):
    return (
        report["checkpoints_matched"]
        and report["selected_maps_matched"]
        and report["all_selections_matched"]
        and not report["differences"]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, default=RUN)
    parser.add_argument("--output", type=Path, default=Path("runs/retraining.json"))
    args = parser.parse_args()
    report = check(args.runs)
    save(args.output, report)
    print(report["stages"], "stages,", report["unique_checkpoints"], "distinct models")
    if not matched(report):
        raise SystemExit(f"Exact reproduction failed. Inspect {args.output}.")
    print("Every stage, parent, decision, metric, training trace and selection matched.")
