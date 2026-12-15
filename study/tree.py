"""A tight separation between fixed and adaptive feedback in the frozen gate grammar.

The constructed ballots abstract away the nine production retrieval programs.
The arm count and number of rounds grow with the binary decision tree.
"""

from __future__ import annotations

import itertools
import json
from dataclasses import replace
from pathlib import Path

from memhelix.evolution.audit import outcomes, plan
from memhelix.evolution.coupling import Dependence
from memhelix.evolution.gates import Ballot, Rule, table
from memhelix.evolution.index import Observation, Question
from memhelix.strategy import schedule


def tree(h):
    if h < 1:
        raise ValueError("positive depth required")
    n = 2**h
    arms = range(n)
    rule = Rule(((0,) * n,), edits=1)
    nodes = {1: 0}
    votes = []
    for i in range(1, n):
        left = nodes[i]
        nodes[2 * i] = left
        nodes[2 * i + 1] = i
        # At round i the first maximum cumulative fit return is attained by arm i.
        group = tuple("yes" if j >= i else "no" for j in arms)
        votes.append(Ballot(f"fit{i}", i - 1, "fit", 0, group, known="yes"))
        # Independent, predetermined logger played 'no' and observed a miss.
        group = tuple("no" if j == left else "yes" for j in arms)
        votes.append(Ballot(f"v{i}", i - 1, "gate", 0, group, excluded="no"))
    choices = [""] * n
    for leaf in range(n, 2 * n):
        choices[nodes[leaf]] = str(leaf % 2)
    target = (
        Observation(Question("later", 2 * n, "later"), ((),) * n, tuple(choices), (None,) * n, 0),
    )
    return table(rule, n - 1, votes), target


def solve_path(stats, target, bits):
    current = stats.copy()
    node = 1
    for bit in bits:
        key = f"v{node}"
        current.replace(replace(current.rows[key], known="yes" if bit else "other", excluded=None))
        node = 2 * node + bit
    if outcomes(current.solve(), target) != {(str(bits[-1]),)}:
        raise ValueError("a leaf cylinder contains an inconsistent output")


def run(h):
    stats, target = tree(h)
    r = stats.solve()
    dep = Dependence(stats, r, target)
    structure = schedule(stats, target=target)
    if (
        not structure.read_once
        or not structure.exact
        or structure.upper != h
        or structure.ask != "v1"
    ):
        raise ValueError("structural certificate disagrees with traversal")
    if dep.fixed != {f"v{i}" for i in range(1, 2**h)}:
        raise ValueError("missed an essential node")
    if len(r.final) != 2**h:
        raise ValueError("missing terminal arm")
    # Each of these paths leaves all off-path replies free. Together the
    # disjoint cylinders cover every completion, even for h=6.
    for bits in itertools.product((0, 1), repeat=h):
        solve_path(stats, target, bits)
    # The strongest generic search is expensive. Check it only at small depth.
    p = plan(stats, target=target, max_rows=4, max_nodes=256)
    if h <= 2 and (not p.exact or p.worst != h):
        raise ValueError("minimax search disagrees with proof")
    return dict(
        depth=h,
        rounds=2**h - 1,
        arms=2**h,
        states=1,
        fixed=len(dep.fixed),
        traversal=h,
        structural_lower=structure.lower,
        structural_upper=structure.upper,
        paths=2**h,
        pairs=dep.pairs,
        controller_nodes=sum(map(len, r.layers)),
        planner_lower=p.lower,
        planner_upper=p.worst,
        planner_exact=p.exact,
    )


def main():
    rows = []
    for h in range(1, 7):
        rows.append(run(h))
        print(rows[-1], flush=True)
    Path("evidence/tree.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
