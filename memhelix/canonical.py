"""Exact fixed questionnaires without a graph of pairs.

A promotion gate compares a sum of integer scores against a threshold. Each
coordinate takes consecutive values. Clipping the unobservable tails recovers
the ordered equivalence classes of its replies. Together with a canonical
order on the two suffix functions these ranks give a complete equality test.

The compiler is read-only. It does not change proposals, validation or serving.
See docs/canonical.md for the assumptions, proof and cost accounting.
"""

from __future__ import annotations

from dataclasses import dataclass

from .evolution.coupling import project
from .evolution.gates import Ballot, Edge, Reach, Tables


@dataclass(frozen=True, slots=True)
class Threshold:
    """A nonconstant Boolean gate on the same ordered reply domains as its peers."""

    ranks: tuple[tuple[int, ...], ...]
    need: int

    @classmethod
    def reduce(cls, scores, need):
        """Remove offsets and merge indistinguishable low or high reply classes."""
        ranks, widths = [], []
        for raw in scores:
            row = tuple(raw)
            lo, hi = min(row), max(row)
            if any(type(x) is not int for x in row) or len(set(row)) != hi - lo + 1:
                raise ValueError("every coordinate must attain consecutive integers")
            ranks.append(tuple(x - lo for x in row))
            widths.append(hi - lo)
            need -= lo
        total = sum(widths)
        if type(need) is not int or not 1 <= need <= total:
            raise ValueError("expected a nonconstant integer threshold")
        reduced = []
        shift = 0
        for row, w in zip(ranks, widths, strict=True):
            floor = max(0, need - 1 - (total - w))
            ceiling = min(w, need)
            reduced.append(tuple(min(ceiling, max(floor, x)) - floor for x in row))
            shift += floor
        return cls(tuple(reduced), need - shift)

    def accepts(self, indices):
        return sum(row[j] for row, j in zip(self.ranks, indices, strict=True)) >= self.need

    def fill(self, amount, *, skip=None):
        """Realize a chosen sum. Each normalized row attains 0 through its maximum."""
        indices = []
        for i, row in enumerate(self.ranks):
            part = 0 if i == skip else min(amount, max(row))
            indices.append(row.index(part))
            amount -= part
        if amount:
            raise ValueError("unattainable sum")
        return indices

    def pivotal(self, i, low=None, high=None):
        """Fix other coordinates so these two ordered replies flip this gate."""
        row = self.ranks[i]
        lo = row.index(0) if low is None else low
        hi = row.index(max(row)) if high is None else high
        if row[lo] >= row[hi]:
            raise ValueError("ordered distinct ranks required")
        x = self.fill(max(0, self.need - row[hi]), skip=i)
        y = x.copy()
        x[i], y[i] = lo, hi
        if self.accepts(x) or not self.accepts(y):
            raise RuntimeError("reply classes were not reduced")
        return x, y

    def separate(self, other):
        """Find a reply vector on which distinct normalized gates disagree."""
        for i, (a, b) in enumerate(zip(self.ranks, other.ranks, strict=True)):
            if a == b:
                continue
            # Production scores have at most three ranks. For each rank of a
            # retain representatives at both extremes of b, then try the converse.
            for left, right, gate in ((a, b, self), (b, a, other)):
                # A pass over adjacent ranks suffices unless their strict orders
                # agree. A split of a tie is caught with the roles reversed.
                minima = [None] * (max(left) + 1)
                maxima = minima.copy()
                for j, (u, v) in enumerate(zip(left, right, strict=True)):
                    if minima[u] is None or v < right[minima[u]]:
                        minima[u] = j
                    if maxima[u] is None or v > right[maxima[u]]:
                        maxima[u] = j
                for lo, hi in zip(maxima[:-1], minima[1:], strict=True):
                    if right[lo] >= right[hi]:
                        for vector in gate.pivotal(i, lo, hi):
                            if self.accepts(vector) != other.accepts(vector):
                                return vector
            raise RuntimeError("distinct rank vectors induced the same ordering")
        if self.need == other.need:
            raise ValueError("equal thresholds")
        return self.fill(min(self.need, other.need))


def _replies(v):
    if v.known is not None:
        return (v.known,)
    available = dict.fromkeys(v.choices)
    available.pop(v.excluded, None)
    other = "_other_"
    while other in available or other == v.excluded:
        other += "_"
    return (other, *available)


def _scores(v, domain, edge):
    p, q = edge.parent[v.state], edge.proposal[v.state]
    a, b = v.choices[p], v.choices[q]
    return tuple(int(y == b) - int(y == a) for y in domain)


@dataclass(frozen=True, slots=True)
class _Node:
    """Children are IDs in the next layer. A constant transition has no gate."""

    low: int
    high: int
    gate: Threshold | None = None

    def separate(self, other, size):
        for x, y in ((self, other), (other, self)):
            if x.low not in (y.low, y.high):
                return [0] * size if x.gate is None else x.gate.fill(0)
            if x.high not in (y.low, y.high):
                return x.gate.fill(x.gate.need)
        if self.gate is None or other.gate is None:
            raise ValueError("equivalent constant transitions")
        return self.gate.separate(other.gate)


def _node(edge, future, votes, domains):
    if edge.high <= 0:
        return _Node(future[edge.parent], future[edge.parent])
    if edge.low > 0:
        return _Node(future[edge.proposal], future[edge.proposal])
    a, b = future[edge.parent], future[edge.proposal]
    if a == b:
        return _Node(a, b)
    # If the larger child ID is reached by retaining the parent, orient
    # the gate in the opposite direction using -margin >= 0.
    scores = (_scores(v, d, edge) for v, d in zip(votes, domains, strict=True))
    if a < b:
        return _Node(a, b, Threshold.reduce(scores, 1))
    return _Node(b, a, Threshold.reduce((tuple(-x for x in r) for r in scores), 0))


class Questionnaire:
    """Compile the exact support of a policy, one action, or a tuple of actions.

    Instances are snapshots. Recompile after an edit or new judgment. Identifier
    equality has meaning only inside one layer of this compilation.
    """

    def __init__(self, table: Tables, *, target=None, cutoff=None):
        reach = table.solve(cutoff)
        self.reach = reach
        self.target = None if target is None else tuple(target)
        n = len(reach.layers)
        self.votes: list[list[Ballot]] = [[] for _ in range(n)]
        for v in table.rows.values():
            if v.split == "gate" and v.epoch < n:
                self.votes[v.epoch].append(v)
        self.domains = [tuple(map(_replies, group)) for group in self.votes]
        self.edges = [{e.parent: e for e in layer} for layer in reach.layers]
        self.ids = [{} for _ in range(n + 1)]
        self.nodes = [[] for _ in range(n)]
        terminal = {}
        for p in reach.final:
            self.ids[n][p] = terminal.setdefault(project(p, self.target), len(terminal))
        sensitive = {}
        self.levels = 0
        self.nonconstant = 0
        for i in reversed(range(n)):
            unique = {}
            for e in reach.layers[i]:
                node = _node(e, self.ids[i + 1], self.votes[i], self.domains[i])
                if node not in unique:
                    unique[node] = len(unique)
                    self.nodes[i].append(node)
                    if node.gate is not None:
                        self.nonconstant += 1
                        for j, row in enumerate(node.gate.ranks):
                            self.levels += len(row)
                            if max(row):
                                sensitive.setdefault(self.votes[i][j].uid, (i, e, j))
                self.ids[i][e.parent] = unique[node]
        self._locations = sensitive
        self.fixed = frozenset(sensitive)

    def different(self, layer, first, second):
        return self.ids[layer][first] != self.ids[layer][second]

    @staticmethod
    def _next(edge: Edge, votes, labels):
        margin = 0
        for v in votes:
            y = labels[v.uid]
            margin += int(y == v.choices[edge.proposal[v.state]])
            margin -= int(y == v.choices[edge.parent[v.state]])
        return edge.proposal if margin > 0 else edge.parent

    def _assignment(self, i, indices):
        return {
            v.uid: d[j] for v, d, j in zip(self.votes[i], self.domains[i], indices, strict=True)
        }

    def witness(self, uid):
        """Return two legal completions different only at the requested coordinate."""
        if uid not in self.fixed:
            raise ValueError("judgment cannot change the target")
        i, edge, j = self._locations[uid]
        prefix = Reach(self.reach.initial, self.reach.layers[:i], (edge.parent,))
        # Reuse the residual reply computed for this row. Searching for a
        # fresh spelling at each step can repeatedly scan the program list.
        common = {}
        for t, (previous, promoted) in enumerate(prefix.path(edge.parent)):
            preferred = previous.proposal if promoted else previous.parent
            for v, domain in zip(self.votes[t], self.domains[t], strict=True):
                choice = v.choices[preferred[v.state]]
                common[v.uid] = (
                    domain[0] if v.known is not None or choice == v.excluded else choice
                )
        node = self.nodes[i][self.ids[i][edge.parent]]
        low, high = node.gate.pivotal(j)
        a = self._assignment(i, low)
        b = self._assignment(i, high)
        p = self._next(edge, self.votes[i], a)
        q = self._next(edge, self.votes[i], b)
        common.update(a)
        for step in range(i + 1, len(self.edges)):
            x = self.nodes[step][self.ids[step][p]]
            y = self.nodes[step][self.ids[step][q]]
            indices = x.separate(y, len(self.votes[step]))
            shared = self._assignment(step, indices)
            common.update(shared)
            p = self._next(self.edges[step][p], self.votes[step], shared)
            q = self._next(self.edges[step][q], self.votes[step], shared)
        if not self.different(len(self.edges), p, q) or a[uid] == b[uid]:
            raise RuntimeError("no distinguishing suffix")
        return ((p, common), (q, {**common, uid: b[uid]}))


def inspect_questions(manager, text, *, scope="", uid=None):
    """Read a live fixed questionnaire, with an optional hypothetical witness."""
    with manager._transaction():
        q = manager._question(text, scope)
        obs = manager._serve.observe(q)
        proof = Questionnaire(manager._log.table, target=(obs,), cutoff=manager._cutoff)
        result = {
            "fixed": sorted(proof.fixed),
            "alternatives": manager._serve.certify(q)["options"],
        }
        if uid is not None:
            result["hypothetical"] = []
            for p, world in proof.witness(uid):
                value, source = obs.read(p)
                labels = {k: y for k, y in world.items() if manager._log.lessons[k].known is None}
                result["hypothetical"].append(
                    {"policy": list(p), "value": value, "citation": source, "labels": labels}
                )
        return result
