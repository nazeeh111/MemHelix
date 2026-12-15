"""Repeat a single adaptation and optionally the corresponding held-out evaluation."""

import argparse
import json
from pathlib import Path

from . import seal
from .adapt import adapt
from .data import SEEDS, N, histories


def row(folder, phase, wanted):
    archive = seal.unpack(folder / f"{phase}.json.gz")
    return next(r for r in archive["records"] if seal.key(r) == wanted)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=N)
    p.add_argument("--history", type=int, default=0)
    p.add_argument("--seed", type=int, choices=SEEDS, default=SEEDS[0])
    p.add_argument("--score", action="store_true")
    p.add_argument("--data", type=Path, default=Path("runs/public"))
    p.add_argument("--receipts", type=Path, default=Path("evidence"))
    a = p.parse_args()
    if a.history not in range(N[a.task]):
        p.error("history index outside study")
    seal.verify()
    if a.task != "studio":
        seal.corpus(a.data, heldout=a.score)
    h = next(x for x in histories(a.data, a.task) if x.index == a.history)
    wanted = a.task, a.history, a.seed
    recorded = row(a.receipts, "adapt", wanted)
    fresh = adapt(h, a.seed)
    if seal.stable(fresh) != seal.stable(recorded):
        raise ValueError("different adaptation results")
    print("Reproduced", wanted, "including numeric policies, removals and audit choices")
    for k, v in fresh["scenarios"].items():
        print(
            k,
            json.dumps(
                {
                    "full_feedback": v["policy"]["fresh"],
                    "feasible": v["possible"],
                    "fixed_judgments": v["dependence"]["fixed"],
                    "refilled_lists": v["work"]["lists"]["lists"],
                }
            ),
        )
    if a.score:
        from .evaluate import score_task, unseen

        extra, later = next(unseen(a.data, a.task, [h]))
        result = score_task(h, extra, later, recorded)
        if seal.stable(result) != seal.stable(row(a.receipts, "score", wanted)):
            raise ValueError("different later outcomes")
        print("Reproduced paired decisions on all held-out queries")


if __name__ == "__main__":
    main()
