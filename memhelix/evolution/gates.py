"""Reachability under incompletely observed, disjoint development rounds.

Actions are categorical values. The empty string represents a deliberate decline.
None is a missing observation. A miss excludes exactly one value. Other values,
including ones outside the observed action set, remain possible. Never infer
the outcome of an action-dependent intervention from another action's reward.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np

Policy = tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Ballot:
    """One observation at its original decision time. Never shared across gates."""

    uid: str
    epoch: int
    split: str
    state: int
    choices: tuple[str, ...]
    known: str | None = None
    excluded: str | None = None

    def __post_init__(self):
        if (
            type(self.epoch) is not int
            or type(self.state) is not int
            or self.split not in ("fit", "gate")
            or self.epoch < 0
            or self.state < 0
            or not isinstance(self.uid, str)
            or not self.uid
            or not isinstance(self.choices, tuple)
            or not self.choices
            or any(not isinstance(a, str) for a in self.choices)
            or any(y is not None and not isinstance(y, str) for y in (self.known, self.excluded))
        ):
            raise ValueError("invalid observation coordinates")
        if self.known is not None and self.excluded is not None:
            raise ValueError("use an adjudicated label or an exclusion")
        if self.split == "fit" and self.known is None:
            raise ValueError("proposal learning requires independent labels")

    def difference(self, old: int, new: int) -> tuple[int, int]:
        a, b = self.choices[old], self.choices[new]
        if a == b:
            return 0, 0
        if self.known is not None:
            delta = int(b == self.known) - int(a == self.known)
            return delta, delta
        return -int(a != self.excluded), int(b != self.excluded)

    def extreme(self, old: int, new: int, high: bool) -> str:
        """An assignment attaining one endpoint, for an inspectable witness."""
        if self.known is not None:
            return self.known
        preferred = self.choices[new if high else old]
        if preferred != self.excluded:
            return preferred
        other = "_other_"
        while other in self.choices or other == self.excluded:
            other += "_"
        return other


@dataclass(frozen=True)
class Rule:
    """Frozen prior logits, integer return scale, and state-edit budget per round."""

    prior: tuple[tuple[int, ...], ...]
    edits: int = 2
    scale: int = 4
    cost: int = 1

    def __post_init__(self):
        rows = tuple(tuple(v for v in row) for row in self.prior)
        if (
            not rows
            or not rows[0]
            or any(len(row) != len(rows[0]) for row in rows)
            or any(type(n) is not int for n in (self.edits, self.scale, self.cost))
            or any(
                type(v) is not int and not isinstance(v, np.integer) for row in rows for v in row
            )
            or self.edits < 1
            or self.scale < 1
            or self.cost < 0
        ):
            raise ValueError("invalid policy rule")
        object.__setattr__(self, "prior", tuple(tuple(map(int, row)) for row in rows))

    @property
    def initial(self) -> Policy:
        return tuple(max(range(len(row)), key=row.__getitem__) for row in self.prior)

    def propose(self, parent: Policy, returns: np.ndarray) -> Policy:
        """Constrained mode of a KL-regularized bandit, with exact integer logits."""
        if (
            len(parent) != len(self.prior)
            or returns.shape != (len(parent), len(self.prior[0]))
            or returns.dtype.kind not in ("i", "u")
        ):
            raise ValueError("wrong policy shape or noninteger returns")
        candidate = list(parent)
        edits = []
        for i, (weights, scores) in enumerate(zip(self.prior, returns.tolist())):
            # Use arbitrary-precision integers for the multiply, add and difference.
            logits = [w + self.scale * r for w, r in zip(weights, scores)]
            best = max(range(len(logits)), key=logits.__getitem__)
            gain = logits[best] - logits[parent[i]] - self.cost
            if gain > 0:
                edits.append((-gain, i, best))
        for _, i, best in sorted(edits)[: self.edits]:
            candidate[i] = best
        return tuple(candidate)


@dataclass(frozen=True, slots=True)
class Edge:
    parent: Policy
    proposal: Policy
    low: int
    high: int
    n: int

    @property
    def result(self):
        if self.parent == self.proposal:
            return "unchanged"
        if self.low > 0:
            return "promote"
        return "reject" if self.high <= 0 else "unknown"

    def children(self):
        if self.low <= 0:
            yield self.parent
        if self.high > 0:
            yield self.proposal


@dataclass(frozen=True)
class Reach:
    initial: Policy
    layers: tuple[tuple[Edge, ...], ...]
    final: tuple[Policy, ...]

    def actions(self, state, choices):
        return tuple(sorted({choices[p[state]] for p in self.final}))

    def path(self, policy: Policy):
        if policy not in self.final:
            raise ValueError("unreachable policy")
        output = []
        for layer in reversed(self.layers):
            edge = next(e for e in layer if policy in e.children())
            output.append((edge, policy != edge.parent))
            policy = edge.parent
        if policy != self.initial:
            raise RuntimeError("missing predecessor")
        return tuple(reversed(output))

    def completion(self, policy: Policy, votes: Iterable[Ballot]):
        """Return one compatible assignment of the missing labels for this path."""
        path = self.path(policy)
        labels = {}
        for v in votes:
            if v.split != "gate" or v.epoch >= len(path):
                continue
            if v.uid in labels:
                raise ValueError("reused gate observation")
            e, take = path[v.epoch]
            labels[v.uid] = v.extreme(e.parent[v.state], e.proposal[v.state], take)
        return labels


class Tables:
    """Additive program returns and sharp pairwise margins, independent of the winning path."""

    def __init__(self, rule: Rule, epochs: int):
        states, arms = np.shape(rule.prior)
        self.rule = rule
        self.returns = np.zeros((epochs, states, arms), dtype=np.int64)
        self.bounds = np.zeros((epochs, states, arms, arms, 2), dtype=np.int64)
        self.counts = np.zeros((epochs, 2), dtype=np.int64)
        self.rows: dict[str, Ballot] = {}

    def _check(self, v):
        epochs, states, arms = self.returns.shape
        if v.epoch >= epochs or v.state >= states or len(v.choices) != arms:
            raise ValueError("vote outside the evaluation grid")

    def _add(self, v, sign):
        i, s = v.epoch, v.state
        self.counts[i, int(v.split == "gate")] += sign
        rewards = np.array([int(v.known == value) for value in v.choices], dtype=np.int64)
        if v.split == "fit":
            self.returns[i, s] += sign * rewards
        elif v.known is not None:
            diff = rewards[None, :] - rewards[:, None]
            self.bounds[i, s] += sign * diff[:, :, None]
        else:
            names = {x: j for j, x in enumerate(v.choices)}
            codes = np.array([names[x] for x in v.choices])
            unequal = codes[:, None] != codes[None, :]
            possible = codes != names.get(v.excluded, -1)
            self.bounds[i, s, :, :, 0] -= sign * (unequal & possible[:, None])
            self.bounds[i, s, :, :, 1] += sign * (unequal & possible[None, :])

    def add(self, v):
        self._check(v)
        if v.uid in self.rows:
            raise ValueError("a decision can enter the ledger only once")
        self.rows[v.uid] = v
        self._add(v, 1)

    def remove(self, uid):
        self._add(self.rows.pop(uid), -1)

    def replace(self, v):
        self._check(v)
        old = self.rows[v.uid]
        if (v.epoch, v.split) != (old.epoch, old.split):
            raise ValueError("cannot reuse feedback in another round")
        self.remove(v.uid)
        self.add(v)

    def copy(self):
        result = Tables(self.rule, len(self.counts))
        result.returns[:] = self.returns
        result.bounds[:] = self.bounds
        result.counts[:] = self.counts
        result.rows = self.rows.copy()
        return result

    def solve(self, cutoff=None, *, strategy="exact", mask=(), max_nodes=65536):
        """Recompute the reachable policy DAG. Merging assumes a Markov proposal."""
        steps = len(self.counts) if cutoff is None else cutoff
        if not 0 <= steps <= len(self.counts):
            raise ValueError("invalid cutoff")
        if strategy not in {"exact", "cautious", "optimistic", "once", "fixed_proposer"}:
            raise ValueError("invalid strategy")
        initial = self.rule.initial
        parents = {initial}
        layers = []
        total = np.zeros_like(np.asarray(self.rule.prior), dtype=np.int64)
        indices = np.arange(len(initial))
        work = 0
        excluded = frozenset(mask)
        for epoch in range(steps):
            total += self.returns[epoch]
            work += len(parents)
            if work > max_nodes:
                raise OverflowError("reachability limit reached, no policy certified")
            layer = []
            children = set()
            for parent in sorted(parents):
                origin = initial if strategy == "fixed_proposer" else parent
                proposal = self.rule.propose(origin, total)
                if epoch in excluded or (strategy == "once" and epoch > 0):
                    proposal = parent
                lo, hi = self.bounds[epoch, indices, parent, proposal].sum(0)
                e = Edge(parent, proposal, int(lo), int(hi), int(self.counts[epoch, 1]))
                layer.append(e)
                if strategy == "cautious":
                    children.add(proposal if lo > 0 else parent)
                elif strategy == "optimistic":
                    children.add(proposal if hi > 0 else parent)
                else:
                    children.update(e.children())
            layers.append(tuple(layer))
            parents = children
        return Reach(initial, tuple(layers), tuple(sorted(parents)))


def table(rule, epochs, votes):
    result = Tables(rule, epochs)
    for v in votes:
        result.add(v)
    return result
