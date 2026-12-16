"""Direct binary-subcube witnesses for the unresolved generated training cases.

The candidate uses one longest path in the canonical graph. This need not
work for every graph. Verification reruns the trainer from raw votes on every
assignment, independently of the canonical compiler and the degree routine.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from memhelix.evolution.index import Index
from memhelix.evolution.weights import supervised
from memhelix.strategy import schedule

from . import seal
from .data import SEEDS
from .run import peak
from .streams import logging, withdrawals
from .studio import studio_history

PATH = Path("evidence/parity.json")
HISTORIES = (22, 30)


def example(n):
    h = studio_history(n, "adapt")
    log, _ = logging(h, SEEDS[0], supervised())
    log.retract(withdrawals(log, h.task, h.index, SEEDS[0])["random"])
    scopes = {r.q.scope for r in h.pending}
    index = Index((*log.index.sources.values(), *(s for s in h.sources if s.scope in scopes)))
    return log.table, tuple(index.observe(r.q) for r in h.pending)


def gates(table):
    result = [[] for _ in table.counts]
    for vote in sorted(table.rows.values(), key=lambda v: v.uid):
        if vote.split == "gate":
            result[vote.epoch].append(vote)
    return result


def candidate(table):
    from memhelix.canonical import Questionnaire

    graph = Questionnaire(table)
    votes = gates(table)
    suffix = {key: [] for key in graph.ids[-1].values()}
    for t in reversed(range(len(graph.nodes))):
        start = {}
        for i, node in enumerate(graph.nodes[t]):
            chosen = []
            if node.gate:
                active = [j for j, rank in enumerate(node.gate.ranks) if max(rank)]
                remaining = max(0, node.gate.need - len(active))
                for j in active:
                    rank = node.gate.ranks[j]
                    low = int(remaining > 0 and max(rank) == 2)
                    remaining -= low
                    pos = votes[t].index(graph.votes[t][j])
                    chosen.append([t, pos, rank.index(low), rank.index(low + 1)])
                if remaining:
                    raise ValueError("cannot make unit steps")
            start[i] = chosen + max((suffix[node.low], suffix[node.high]), key=len)
        suffix = start
    return suffix[graph.ids[0][graph.reach.initial]]


def options(v):
    # None stands for every legal label different from all program predictions.
    if v.known is not None:
        return [v.known]
    return [None] + list(dict.fromkeys(y for y in v.choices if y != v.excluded))


def evaluate(table, cube):
    """Run all assignment IDs through every round, grouping by their current policy."""
    if not 1 <= len(cube) <= 20:
        raise ValueError("unexpected subcube size")
    rows = gates(table)
    axes = {}
    for k, entry in enumerate(cube):
        if len(entry) != 4 or any(type(j) is not int or j < 0 for j in entry):
            raise ValueError("invalid axis")
        t, j, a, b = entry
        v = rows[t][j]
        choices = options(v)
        if v.known is not None or v.uid in axes or a == b or max(a, b) >= len(choices):
            raise ValueError("axis is fixed, repeated or infeasible")
        axes[v.uid] = (k, choices[a], choices[b])

    def best(row):
        return max(range(len(row)), key=row.__getitem__)

    size = 1 << len(cube)
    weights = [list(s) for s in table.rule.prior]
    current = {tuple(map(best, weights)): np.arange(size, dtype=np.int64)}
    for t, layer in enumerate(rows):
        for f in table.rows.values():
            if f.epoch == t and f.split == "fit":
                for j, prediction in enumerate(f.choices):
                    weights[f.state][j] += table.rule.scale * int(prediction == f.known)
        following = defaultdict(list)
        preferred = list(map(best, weights))
        for p, mask in current.items():
            gain = [
                w[a] - w[b] - table.rule.cost
                for w, a, b in zip(weights, preferred, p, strict=True)
            ]
            q = list(p)
            for j in sorted(range(len(p)), key=gain.__getitem__, reverse=True)[: table.rule.edits]:
                if gain[j] > 0:
                    q[j] = preferred[j]
            margins = np.zeros(len(mask), dtype=np.int32)
            for v in layer:
                old, new = v.choices[p[v.state]], v.choices[q[v.state]]
                if v.uid in axes:
                    k, a, b = axes[v.uid]
                    margins += np.where(
                        (mask >> k) & 1, (new == b) - (old == b), (new == a) - (old == a)
                    ).astype(np.int32)
                else:
                    # A known value, or the residual class giving both programs zero.
                    margins += (new == v.known) - (old == v.known)
            keep = margins <= 0
            if keep.any():
                following[p].append(mask[keep])
            if not keep.all():
                following[tuple(q)].append(mask[~keep])
        current = {p: np.concatenate(indices) for p, indices in following.items()}
    if not np.array_equal(np.sort(np.concatenate(list(current.values()))), np.arange(size)):
        raise ValueError("lost or repeated assignments")
    return current


def tally(worlds, target):
    size = sum(len(x) for x in worlds.values())
    parity = np.array([False])
    while len(parity) < size:
        parity = np.concatenate((parity, ~parity))
    counts = defaultdict(lambda: [0, 0])
    for p, mask in worlds.items():
        action = p if target is None else tuple(x.choices[p[x.state]] for x in target)
        odd = int(parity[mask].sum())
        counts[action][0] += len(mask) - odd
        counts[action][1] += odd
    return sorted(counts.values())


def witness(n, cube=None):
    table, queue = example(n)
    cube = candidate(table) if cube is None else cube
    worlds = evaluate(table, cube)
    targets = {"controller": None, "queue": queue}
    for i, q in enumerate(queue):
        plan = schedule(table, target=(q,))
        if plan.lower < plan.upper:
            targets[f"item_{i}"] = (q,)
    checks = {}
    for name, target in targets.items():
        plan = schedule(table, target=target)
        output = tally(worlds, target)
        if (
            plan.lower >= plan.upper
            or plan.upper != len(cube)
            or not any(a != b for a, b in output)
        ):
            raise ValueError(f"failed independent lower bound on {n} {name}: {output}")
        checks[name] = dict(even_odd=output, earlier=[plan.lower, plan.upper])
    return dict(history=n, axes=cube, assignments=1 << len(cube), projections=checks)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    start, cpu = time.perf_counter(), time.process_time()
    stamp = seal.digest([seal.verify(), seal.sha(Path(__file__).read_bytes())])
    if a.write:
        rows = [witness(n) for n in HISTORIES]
        record = dict(
            stamp=stamp,
            records=rows,
            cost=dict(
                cpu=time.process_time() - cpu, wall=time.perf_counter() - start, peak=peak()
            ),
        )
        PATH.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    else:
        record = json.loads(PATH.read_bytes())
        if record["stamp"] != stamp:
            raise ValueError("changed witness verifier")
        for n, stored in zip(HISTORIES, record["records"], strict=True):
            if stored != witness(n, stored["axes"]):
                raise ValueError("unreproducible signed sum")
    for r in record["records"]:
        print(r["history"], r["assignments"], r["projections"])


if __name__ == "__main__":
    main()
