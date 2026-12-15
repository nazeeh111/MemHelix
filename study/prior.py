"""Supervised conditional Bernoulli model. All future policy updates use separate logs."""

import argparse
import json
from pathlib import Path
from time import perf_counter, process_time

import numpy as np

from memhelix.evolution.index import PROGRAMS, STATES, A, Index

from .data import histories

OUTPUT = Path("memhelix/evolution/prior.json")


def train(root):
    counts = np.zeros(STATES, dtype=np.int64)
    success = np.zeros((STATES, A), dtype=np.int64)
    for task in ("clinc", "sgd"):
        for h in histories(root, task, "prior"):
            index = Index(h.sources)
            for trial in h.learning:
                obs = index.observe(trial.q)
                counts[obs.state] += 1
                success[obs.state] += [int(c == trial.label) for c in obs.choices]
    # One pseudo-success and one pseudo-miss. A weak quantized prior,
    # equivalent to eight contextual pseudo-observations at scale one.
    weights = [
        [round(8 * (int(w) + 1) / (int(n) + 2)) for w in row] for n, row in zip(counts, success)
    ]
    return dict(
        programs=list(PROGRAMS),
        weights=weights,
        trials=counts.tolist(),
        correct=success.tolist(),
        update=dict(edits=2, scale=4, cost=1),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--write", action="store_true")
    p.add_argument("--meter", type=Path)
    a = p.parse_args()
    t, c = perf_counter(), process_time()
    obj = train(a.root)
    wall, cpu = perf_counter() - t, process_time() - c
    meter = dict(wall=wall, cpu=cpu, rows=sum(obj["trials"]), weights=STATES * A)
    if a.meter:
        a.meter.write_text(json.dumps(meter, indent=2) + "\n")
    if a.write:
        OUTPUT.write_text(json.dumps(obj, indent=2) + "\n")
    elif obj != json.loads(OUTPUT.read_text()):
        raise ValueError("supervised initialization changed")
    print(meter)
    for s, (n, w) in enumerate(zip(obj["trials"], obj["weights"])):
        print(s, n, w, PROGRAMS[int(np.argmax(w))])


if __name__ == "__main__":
    main()
