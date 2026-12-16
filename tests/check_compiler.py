"""Wider post-study checks of canonical forms and realizable distinguishing worlds."""

import argparse
import json
import random
from pathlib import Path

from memhelix.canonical import Questionnaire
from study.compiler import partition
from study.diagrams import compile_ordered
from tests.test_canonical import crosscheck, trials, truth_tables


def exercise():
    randomizer = random.Random(6827)
    counts = {}
    for n in (1, 2, 3):
        k, gates = truth_tables(n)
        counts[f"arity_{n}"] = dict(input_gates=k, distinct_functions=len(gates))
    for _ in range(10000):
        a, b = randomizer.sample(gates, 2)
        x = a.separate(b)
        if a.accepts(x) == b.accepts(x):
            raise ValueError("incorrect gate separation")
    suffix = witness = 0
    for stats, target in trials(500):
        checked, worlds = crosscheck(stats, target)
        suffix += checked
        witness += worlds
        fast = Questionnaire(stats, target=target)
        ordered = compile_ordered(stats, fast.reach, target)
        if fast.fixed != ordered.fixed or any(
            partition(a) != partition(b) for a, b in zip(fast.ids, ordered.ids, strict=True)
        ):
            raise ValueError("different decision diagrams")
    return dict(
        tables=counts,
        three_coordinate_pairs=10000,
        generated_histories=500,
        suffix_pairs=suffix,
        direct_witness_checks=witness,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    a = parser.parse_args()
    counts = exercise()
    path = Path("evidence/compiler-check.json")
    if a.write:
        path.write_text(json.dumps(counts, sort_keys=True, indent=2) + "\n")
    if json.loads(path.read_bytes()) != counts:
        raise ValueError("different compiler checks")
    print(counts)
