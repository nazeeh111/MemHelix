"""Ordered multi-valued decision diagram control for fresh validation labels.

Expand each partial margin in a fixed row order, skip forced subtrees and
intern equal successor vectors. This code does not use paired replay or the
threshold normalization being evaluated.
"""

from dataclasses import dataclass

from memhelix.evolution.coupling import project


def increments(v, edge):
    if v.known is not None:
        replies = [v.known]
    else:
        # None is not a predicted class. It stands for all unmatched labels.
        replies = [None, *sorted(set(v.choices) - {v.excluded})]
    a = v.choices[edge.parent[v.state]]
    b = v.choices[edge.proposal[v.state]]
    return tuple(int(b == y) - int(a == y) for y in replies)


@dataclass(frozen=True)
class Diagram:
    fixed: frozenset[str]
    ids: list
    internal: int
    cells: int


def compile_ordered(table, reach, target=None):
    target = None if target is None else tuple(target)
    m = len(reach.layers)
    rows = [[] for _ in range(m)]
    for v in table.rows.values():
        if v.split == "gate" and v.epoch < m:
            rows[v.epoch].append(v)
    ids = [{} for _ in range(m + 1)]
    unique = {}
    for p in reach.final:
        ids[-1][p] = unique.setdefault((None, project(p, target)), len(unique))
    terminals = len(unique)
    fixed = set()
    cells = 0
    for t in reversed(range(m)):
        layer = ids[t + 1]
        for edge in reach.layers[t]:
            p, q = edge.parent, edge.proposal
            if edge.low > 0:
                ids[t][p] = layer[q]
                continue
            if edge.high <= 0 or layer[p] == layer[q]:
                ids[t][p] = layer[p]
                continue
            # Add constant rows to the initial margin. A variable decision
            # node is reachable only where the remaining votes can still
            # change the sign. The complement of that band is forced.
            variables = []
            lo = hi = 0
            for v in rows[t]:
                ds = increments(v, edge)
                if min(ds) == max(ds):
                    lo += ds[0]
                    hi += ds[0]
                else:
                    variables.append((v.uid, ds))
            before = []
            for uid, ds in variables:
                before.append((lo, hi, uid, ds))
                lo += min(ds)
                hi += max(ds)
            if (lo, hi) != (edge.low, edge.high):
                raise ValueError("inconsistent feasible margins")
            after = {}
            after_lo, after_hi = 1, 0
            reject, accept = layer[p], layer[q]
            for left, right, uid, ds in reversed(before):
                low = max(left, 1 + right - hi)
                high = min(right, left - lo)
                current = {}
                for acc in range(low, high + 1):
                    cells += 1
                    children = tuple(
                        reject
                        if acc + d < after_lo
                        else accept
                        if acc + d > after_hi
                        else after[acc + d]
                        for d in ds
                    )
                    if all(c == children[0] for c in children):
                        current[acc] = children[0]
                    else:
                        fixed.add(uid)
                        current[acc] = unique.setdefault((uid, children), len(unique))
                after, after_lo, after_hi = current, low, high
            ids[t][p] = after[before[0][0]]
    return Diagram(frozenset(fixed), ids, len(unique) - terminals, cells)
