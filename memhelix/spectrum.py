"""Read-only audit bounds for one decision, a queue or a complete controller.

Compute the product-space degree without enumerating label completions. The
integer polynomial is a proof device. Its coefficients are not probabilities
that a user would choose a particular label. See docs/spectrum.md.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from math import prod

from .canonical import Questionnaire
from .strategy import schedule


@dataclass(frozen=True, slots=True)
class Spectrum:
    """Level sums of squared norms, scaled to integers by the denominator."""

    weights: tuple[int, ...]
    denominator: int
    transitions: int
    peak_cells: int

    @property
    def degree(self):
        return len(self.weights) - 1


def _weights(a, b, shift):
    """Group pairs of replies by the two margin increments they produce."""
    q = len(a)
    left, right = Counter(a), Counter(b)
    joint = Counter(zip(a, b, strict=True))
    return [
        (u, v, n * m + ((q * joint[u, v] - n * m) << shift))
        for u, n in left.items()
        for v, m in right.items()
    ]


def spectrum(graph, *, max_transitions=2_000_000, max_bits=32_768, max_cells=8_192):
    """Evaluate the signed pair recurrence once at a radix exceeding all coefficients.

    graph is a Questionnaire compiled for the requested projection. Resource
    limits cause an exception before any incomplete result can be certified.
    """
    if min(max_transitions, max_bits, max_cells) < 1:
        raise ValueError("positive capacity limits required")
    # Coordinates already proved irrelevant can be omitted in both copies.
    active = [
        [(j, len(ds[j])) for j, v in enumerate(vs) if v.uid in graph.fixed]
        for vs, ds in zip(graph.votes, graph.domains, strict=True)
    ]
    m = len(graph.fixed)
    if not m:
        return Spectrum((1,), 1, 0, 1)
    if m > max_bits:
        raise OverflowError("audit polynomial too large")
    total = prod(q for row in active for _, q in row) ** 2
    shift = total.bit_length()
    if (m + 1) * shift > max_bits:
        raise OverflowError("audit polynomial too large")
    root = graph.ids[0][graph.reach.initial]
    pairs = {(root, root): 1}
    count, peak = 0, 1
    for nodes, variables in zip(graph.nodes, active, strict=True):
        following = defaultdict(int)
        for (i, j), value in pairs.items():
            if value == 0:
                continue
            a, b = nodes[i], nodes[j]
            r = a.gate.need if a.gate else 0
            s = b.gate.need if b.gate else 0
            partial = {(0, 0): value}
            for pos, q in variables:
                first = a.gate.ranks[pos] if a.gate else (0,) * q
                second = b.gate.ranks[pos] if b.gate else (0,) * q
                kernel = _weights(first, second, shift)
                count += len(partial) * len(kernel)
                if count > max_transitions:
                    raise OverflowError("audit transition limit")
                acc = defaultdict(int)
                for (x, y), z in partial.items():
                    if z:
                        for u, v, weight in kernel:
                            acc[min(r, x + u), min(s, y + v)] += z * weight
                peak = max(peak, len(acc))
                if peak > max_cells:
                    raise OverflowError("audit margin cell limit")
                partial = acc
            count += len(partial)
            if count > max_transitions:
                raise OverflowError("audit transition limit")
            for (x, y), z in partial.items():
                if z:
                    following[a.high if x == r else a.low, b.high if y == s else b.low] += z
            peak = max(peak, len(following))
            if peak > max_cells:
                raise OverflowError("audit state pair limit")
        pairs = following
    value = sum(ways for (a, b), ways in pairs.items() if a == b)
    if value <= 0:
        raise ArithmeticError("invalid agreement polynomial")
    weights = []
    mask = (1 << shift) - 1
    while value:
        weights.append(value & mask)
        value >>= shift
    if sum(weights) != total or not 2 <= len(weights) <= m + 1:
        raise ArithmeticError("invalid integer spectrum")
    return Spectrum(tuple(weights), total, count, peak)


@dataclass(frozen=True, slots=True)
class Budget:
    """Ask this next question, then recompute after the actual reply."""

    ask: str | None
    fixed: int
    lower: int
    upper: int
    structural_lower: int
    structural_upper: int
    degree: int | None
    cases: int
    transitions: int
    capped: bool

    @property
    def exact(self):
        return self.lower == self.upper


def budget(table, *, target=None, cutoff=None, max_replies=256, **limits):
    """Tighten the structural bounds and optionally try all first questions once.

    Limits apply to each degree calculation. If a spectrum exceeds them,
    the existing structural bounds remain valid. The separate policy and
    pair-graph safety limits still raise if they cannot build a valid graph.
    """
    if type(max_replies) is not int or max_replies < 0:
        raise ValueError("max_replies must be a nonnegative integer")
    targets = tuple(target) if target is not None else None
    count, capped = 0, False

    def estimate(stats):
        nonlocal count, capped
        base = schedule(stats, target=targets, cutoff=cutoff)
        graph = Questionnaire(stats, target=targets, cutoff=cutoff)
        if base.fixed != len(graph.fixed):
            raise ArithmeticError("different audit support sizes")
        try:
            z = spectrum(graph, **limits)
        except OverflowError:
            capped = True
            return base, graph, None
        if not base.degree <= z.degree <= base.upper:
            raise ArithmeticError("inconsistent degree bounds")
        count += z.transitions
        return base, graph, z.degree

    base, graph, degree = estimate(table)
    ask, upper = base.ask, base.upper
    lower = max(base.lower, degree or 0)
    examined = 0
    if lower < upper:
        domains = {
            vote.uid: replies
            for layer, ds in zip(graph.votes, graph.domains, strict=True)
            for vote, replies in zip(layer, ds, strict=True)
            if vote.uid in graph.fixed
        }
        if sum(map(len, domains.values())) <= max_replies:
            minimum = len(graph.fixed)
            for uid, replies in sorted(domains.items()):
                left = right = 0
                for y in replies:
                    child = table.copy()
                    child.replace(replace(table.rows[uid], known=y, excluded=None))
                    bounds, _, d = estimate(child)
                    left = max(left, bounds.lower, d or 0)
                    right = max(right, bounds.upper)
                    examined += 1
                minimum = min(minimum, 1 + left)
                if 1 + right < upper:
                    ask, upper = uid, 1 + right
            lower = max(lower, minimum)
        else:
            capped = True
    if not 0 <= lower <= upper <= base.fixed:
        raise ArithmeticError("inconsistent adaptive bounds")
    return Budget(
        ask, base.fixed, lower, upper, base.lower, base.upper, degree, examined, count, capped
    )


def queue_budget(manager, requests, **options):
    """Price a batch of (query, scope) pairs at one snapshot. No judgment is delivered."""

    def pair(item):
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            raise ValueError("expected a (text, scope) pair")
        return item[0], item[1]

    # Consume the caller's iterable before opening a read transaction.
    pending = tuple(map(pair, requests))
    with manager._transaction():
        targets = tuple(
            manager._serve.observe(manager._question(text, scope)) for text, scope in pending
        )
        return budget(manager._log.table, cutoff=manager._cutoff, target=targets, **options)
