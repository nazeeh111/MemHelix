"""Acquire external judgments for a particular action or an entire controller.

A judgment reveals the class for one development request, never a score of an
unchosen intervention. Acquisition sees no hidden labels, future tasks or test set.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace

from .coupling import Dependence, project
from .gates import Reach, Tables


def outcomes(reach, target):
    target = None if target is None else tuple(target)
    return frozenset(project(p, target) for p in reach.final)


def relevant(reach: Reach, target=None):
    """Find uncertain comparisons that still have more than one possible output."""
    target = None if target is None else tuple(target)
    downstream = {p: frozenset([project(p, target)]) for p in reach.final}
    for i in range(len(reach.layers) - 1, -1, -1):
        before = {}
        for e in reach.layers[i]:
            left = downstream[e.parent] if e.low <= 0 else frozenset()
            right = downstream[e.proposal] if e.high > 0 else frozenset()
            before[e.parent] = left | right
            if left and right and len(before[e.parent]) > 1:
                # Equal child projections can mask dependence on future judgments.
                # Such rows are kept by the exact planner even when this score is zero.
                impact = sum(
                    len({p[s] for p in left} ^ {p[s] for p in right})
                    for s in range(len(next(iter(left))))
                )
                yield i, e, impact
        downstream = before


def comparisons(table, reach, target):
    uncertain = defaultdict(list)
    for v in table.rows.values():
        if v.split == "gate" and v.known is None and v.epoch < len(reach.layers):
            uncertain[v.epoch].append(v)
    for i, edge, impact in relevant(reach, target):
        for v in uncertain[i]:
            old, new = edge.parent[v.state], edge.proposal[v.state]
            low, high = v.difference(old, new)
            if high > low:
                yield v, old, new, high - low, edge, impact


def answers(table, reach, target=None):
    """Finite, exact partition of open-world replies by their comparison signatures."""
    values = defaultdict(set)
    for v, old, new, *_ in comparisons(table, reach, target):
        values[v.uid].update((v.choices[old], v.choices[new]))
    for uid, options in values.items():
        v = table.rows[uid]
        options.discard(v.excluded)
        other = "_other_"
        while other in v.choices or other == v.excluded:
            other += "_"
        options.add(other)
    return {k: tuple(sorted(v)) for k, v in values.items()}


def priorities(table: Tables, reach: Reach, method="terminal", target=None):
    """Heuristics. The score uses only the surviving log and any pending queries."""
    target = None if target is None else tuple(target)
    if method == "essential":
        return {k: 1 for k in Dependence(table, reach, target).fixed}
    if method not in ("terminal", "margin", "disagreement", "uniform", "recent", "one_step"):
        raise ValueError("unknown acquisition policy")
    if method == "uniform":
        return {
            v.uid: 1
            for v in table.rows.values()
            if v.split == "gate" and v.known is None and v.epoch < len(reach.layers)
        }
    if method == "one_step":
        # Unknown class probabilities. Average contraction over reply classes is a
        # selection rule, not a posterior or an identification claim.
        size = len(outcomes(reach, target))
        scores = {}
        scratch = table.copy()
        for uid, choices in answers(table, reach, target).items():
            old = table.rows[uid]
            counts = []
            for choice in choices:
                scratch.replace(replace(old, known=choice, excluded=None))
                counts.append(len(outcomes(scratch.solve(len(reach.layers)), target)))
            scratch.replace(old)
            scores[uid] = 1 + size - sum(counts) / len(counts)
        return scores
    priority = defaultdict(float)
    for v, _, _, width, edge, impact in comparisons(table, reach, target):
        need = min(1 - edge.low, edge.high)
        if method == "terminal":
            priority[v.uid] += impact * width / need
        elif method == "margin":
            priority[v.uid] += width / need
        elif method == "recent":
            priority[v.uid] = v.epoch + 1
        else:
            priority[v.uid] = 1
    return {k: v for k, v in priority.items() if v > 0}


def next_audit(table, reach=None, *, method="terminal", tie=None, target=None):
    target = None if target is None else tuple(target)
    reach = table.solve() if reach is None else reach
    if len(outcomes(reach, target)) <= 1:
        return None
    scores = priorities(table, reach, method, target)
    if not scores:
        scores = priorities(table, reach, "margin", target)
    if not scores:
        raise RuntimeError("unresolved outcomes without an unresolved gate")
    return min(scores, key=lambda k: (-scores[k], tie[k] if tie else k, k))


@dataclass(frozen=True)
class Plan:
    ask: str | None
    worst: int
    exact: bool
    nodes: int
    relevant: int
    lower: int


def plan(table, *, cutoff=None, target=None, max_nodes=512, max_rows=8, tie=None):
    """Minimum worst-case number of unit-cost labels, or a marked upper bound.

    A completed search is minimax over adaptive strategies for the pending target.
    On game-tree exhaustion, request one relevant label, with a conservative bound
    obtained by asking for all relevant labels. Underlying policy or pair budget
    exhaustion raises OverflowError. No approximate certification.
    """
    target = None if target is None else tuple(target)
    scratch = table.copy()
    seen = {}
    nodes = 0
    reach = table.solve(cutoff)
    if len(outcomes(reach, target)) == 1:
        return Plan(None, 0, True, 1, 0, 0)
    proof = Dependence(table, reach, target)
    initial = proof.fixed
    if not initial:
        raise RuntimeError("no separating judgment")

    lower = max(1, len(proof.pivotal))

    def rank(ids, values, current):
        scores = priorities(values, current, "terminal", target)
        margins = priorities(values, current, "margin", target)
        return sorted(
            ids, key=lambda k: (-scores.get(k, 0), -margins.get(k, 0), tie[k] if tie else k, k)
        )

    if len(initial) == lower:
        return Plan(rank(initial, table, reach)[0], lower, True, 1, len(initial), lower)

    def visit(key):
        nonlocal nodes
        if key in seen:
            return seen[key]
        if nodes >= max_nodes:
            raise OverflowError("audit planning limit")
        nodes += 1
        current = scratch.solve(cutoff)
        if len(outcomes(current, target)) <= 1:
            seen[key] = 0, None
            return seen[key]
        dependency = Dependence(scratch, current, target) if key else proof
        candidates = answers(scratch, current, target)
        options = {k: candidates[k] for k in dependency.fixed}
        if not options:
            raise RuntimeError("unreachable ambiguity")
        order = rank(options, scratch, current)
        bound = max(1, len(dependency.pivotal))
        if bound == len(order):
            seen[key] = bound, order[0]
            return seen[key]
        best, ask = len(options) + 1, None
        for k in order:
            old = scratch.rows[k]
            cost = 1
            for y in options[k]:
                scratch.replace(replace(old, known=y, excluded=None))
                try:
                    cost = max(cost, 1 + visit(key | {(k, y)})[0])
                finally:
                    scratch.replace(old)
                if cost >= best:
                    break
            if cost < best:
                best, ask = cost, k
            if best == bound:
                break
        if ask is None:
            raise RuntimeError("missing audit decision")
        seen[key] = best, ask
        return seen[key]

    if len(initial) <= min(max_rows, 256):
        try:
            worst, ask = visit(frozenset())
            return Plan(ask, worst, True, nodes, len(initial), worst)
        except OverflowError:
            pass
    return Plan(rank(initial, table, reach)[0], len(initial), False, nodes, len(initial), lower)
