"""Pointwise dependence of a replayed decision on a single withheld judgment.

Two hypothetical histories must share later labels to show that an earlier
label matters. Comparing their sets of terminal answers loses this information.
"""

from __future__ import annotations

from collections import defaultdict

from .gates import Reach


def project(policy, target):
    """None asks to identify the full policy. A target asks only for its answers."""
    if target is None:
        return policy
    return tuple(o.choices[policy[o.state]] for o in target)


def outputs(v, edge):
    return v.choices[edge.parent[v.state]], v.choices[edge.proposal[v.state]]


def reply(v, edges):
    if v.known is not None:
        return (v.known,)
    values = {y for e in edges for y in outputs(v, e)}
    values.discard(v.excluded)
    other = "_other_"
    while other in values or other == v.excluded:
        other += "_"
    return sorted(values | {other})


def joint(votes, first, second, *, witness=False):
    """Reachable pairs of integer margins, optionally with one realization each."""
    rows = {(0, 0): () if witness else None}
    for v in votes:
        a, b = outputs(v, first)
        c, d = outputs(v, second)
        increments = {}
        for y in reply(v, (first, second)):
            increments[(int(y == b) - int(y == a), int(y == d) - int(y == c))] = y
        grown = {}
        for (x, z), history in rows.items():
            for (u, w), y in increments.items():
                key = x + u, z + w
                if key not in grown:
                    grown[key] = history + ((v.uid, y),) if witness else None
        rows = grown
    return rows


class Dependence:
    """Minimal fixed questionnaire and a lower bound on adaptive worst-case cost."""

    def __init__(self, table, reach: Reach, target=None, *, pair_limit=262144):
        self.reach = reach
        self.target = None if target is None else tuple(target)
        self.steps = len(reach.layers)
        self.edges = [{e.parent: e for e in layer} for layer in reach.layers]
        self.gates = defaultdict(list)
        self.table = table
        for v in table.rows.values():
            if v.split == "gate" and v.epoch < self.steps:
                self.gates[v.epoch].append(v)
        self.cache = {}
        self.baseline = {}
        self.limit = pair_limit
        self.pairs = 0
        self.cells = 0
        self.sensitive = {}
        for i, layer in enumerate(reach.layers):
            for edge in layer:
                if edge.low <= 0 < edge.high and self.separate(i + 1, edge.parent, edge.proposal):
                    for v in self.gates[i]:
                        if v.known is None and self.variable(v, edge):
                            self.sensitive.setdefault(v.uid, edge)
        self.fixed = frozenset(self.sensitive)
        self.pivotal = frozenset(self._lower())
        if not self.pivotal <= self.fixed:
            raise RuntimeError("pivotal set exceeded the fixed questionnaire")

    @staticmethod
    def variable(v, edge):
        low, high = v.difference(edge.parent[v.state], edge.proposal[v.state])
        return low < high

    def successors(self, i, p, q, *, witness=False):
        a, b = self.edges[i][p], self.edges[i][q]
        # A forced branch is feasible under every label assignment.
        if not witness and (a.result != "unknown" or b.result != "unknown"):
            return {(x, y): None for x in a.children() for y in b.children()}
        rows = joint(self.gates[i], a, b, witness=witness)
        self.cells += len(rows)
        return {
            (a.proposal if x > 0 else p, b.proposal if y > 0 else q): history
            for (x, y), history in rows.items()
        }

    def separate(self, i, p, q):
        """Can the same suffix produce different answers from these two states?"""
        root = i, min(p, q), max(p, q)
        stack = [(root, None)]
        while stack:
            key, children = stack.pop()
            if key in self.cache:
                continue
            step, a, b = key
            if a == b:
                self.cache[key] = False
            elif step == self.steps:
                self.cache[key] = project(a, self.target) != project(b, self.target)
            elif children is not None:
                self.cache[key] = any(self.cache[k] for k in children)
            else:
                self.pairs += 1
                if self.pairs > self.limit:
                    raise OverflowError("coupled search exhausted its budget")
                children = tuple(
                    (step + 1, min(x, y), max(x, y)) for x, y in self.successors(step, a, b)
                )
                stack.append((key, children))
                stack.extend((child, None) for child in children if child not in self.cache)
        return self.cache[root]

    def zero(self, i, p):
        """Suffix outcome when all unknown labels are outside observed alternatives."""
        path = []
        while i < self.steps and (i, p) not in self.baseline:
            e = self.edges[i][p]
            margin = sum(
                v.difference(p[v.state], e.proposal[v.state])[0]
                for v in self.gates[i]
                if v.known is not None
            )
            child = e.proposal if margin > 0 else p
            path.append((i, p, margin, child))
            i, p = i + 1, child
        output = project(p, self.target) if i == self.steps else self.baseline[i, p][0]
        for i, p, margin, child in path:
            self.baseline[i, p] = output, margin, child
        return output

    def _lower(self):
        # All these variables can individually flip the same reference completion.
        # Any adaptive method must inspect them on its path for that completion.
        p = self.reach.initial
        self.zero(0, p)
        for i in range(self.steps):
            e = self.edges[i][p]
            _, margin, child = self.baseline[i, p]
            if e.low <= 0 < e.high and self.zero(i + 1, p) != self.zero(i + 1, e.proposal):
                for v in self.gates[i]:
                    if v.known is None:
                        lo, hi = v.difference(p[v.state], e.proposal[v.state])
                        if margin + lo <= 0 < margin + hi:
                            yield v.uid
            p = child

    def witness(self, uid):
        """Two feasible full assignments differing only in the requested judgment."""
        if uid not in self.sensitive:
            raise ValueError("judgment cannot change the target")
        row = self.table.rows[uid]
        i = row.epoch
        edge = self.sensitive[uid]
        prefix = Reach(self.reach.initial, self.reach.layers[:i], (edge.parent,))
        common = prefix.completion(edge.parent, self.table.rows.values())
        others = [v for v in self.gates[i] if v.uid != uid]
        a, b = edge.parent[row.state], edge.proposal[row.state]
        lo, hi = row.difference(a, b)
        sums = joint(others, edge, edge, witness=True)
        match = next(hist for (s, _), hist in sums.items() if s + lo <= 0 < s + hi)
        common.update(match)
        p, q = edge.parent, edge.proposal
        for j in range(i + 1, self.steps):
            pairs = self.successors(j, p, q, witness=True)
            (p, q), hist = next(
                (pair, hist) for pair, hist in pairs.items() if self.separate(j + 1, *pair)
            )
            common.update(hist)
        return (
            (p, {**common, uid: row.extreme(a, b, False)}),
            (q, {**common, uid: row.extreme(a, b, True)}),
        )
