"""Certified feedback budgets from the structure of a replay graph.

This module reads a completed policy DAG. It does not alter policy learning or
promotion. See docs/questionnaires.md for the degree certificate.
"""

from __future__ import annotations

from dataclasses import dataclass

from .evolution.coupling import Dependence


@dataclass(frozen=True)
class Schedule:
    """An attainable worst-case upper bound and two independently valid lower bounds."""

    ask: str | None
    lower: int
    upper: int
    degree: int
    pivotal: int
    fixed: int
    read_once: bool
    exact: bool


@dataclass(frozen=True, slots=True)
class _Node:
    support: frozenset[str]
    first: str | None
    degree: int
    cost: int
    tree: bool


def schedule(table, *, cutoff=None, target=None, tie=None):
    """Plan an answer or policy audit, using only information available now.

    Call again after each judgment. An exact cost is a worst-case guarantee,
    not a prediction of how many labels this particular history will require.
    """
    reach = table.solve(cutoff)
    target = None if target is None else tuple(target)
    proof = Dependence(table, reach, target)
    leaf = _Node(frozenset(), None, 0, 0, True)
    after = dict.fromkeys(reach.final, leaf)
    for i in range(len(reach.layers) - 1, -1, -1):
        before = {}
        for e in reach.layers[i]:
            p, q = e.parent, e.proposal
            if e.high <= 0:
                before[p] = after[p]
                continue
            if e.low > 0:
                before[p] = after[q]
                continue
            left, right = after[p], after[q]
            if not proof.separate(i + 1, p, q):
                # The children agree for every common completion, so no test
                # at this gate is necessary. Choose a representation of that function.
                if left.support != right.support:
                    raise RuntimeError("equivalent functions have different support")
                before[p] = _Node(
                    left.support,
                    (left if left.cost <= right.cost else right).first,
                    max(left.degree, right.degree),
                    min(left.cost, right.cost),
                    left.tree or right.tree,
                )
                continue
            varying = {v.uid for v in proof.gates[i] if v.known is None and proof.variable(v, e)}
            if not varying:
                raise RuntimeError("a split has no variable judgment")
            n = len(varying)
            shared = len(left.support & right.support)
            depth = max(left.degree, right.degree)
            # A monomial using more coordinates than the overlap cannot cancel.
            # Otherwise each child can still be isolated by fixing this gate.
            degree = n + depth if depth > shared else max(n, depth)
            first = min(varying, key=lambda k: (tie[k] if tie is not None else k, k))
            before[p] = _Node(
                left.support | right.support | varying,
                first,
                degree,
                n + max(left.cost, right.cost),
                left.tree and right.tree and not shared,
            )
        after = before
    root = after[reach.initial]
    lower = max(root.degree, len(proof.pivotal))
    if (
        root.support != proof.fixed
        or lower > root.cost
        or root.cost > len(root.support)
        or (root.tree and root.degree != root.cost)
    ):
        raise RuntimeError("inconsistent feedback bounds")
    return Schedule(
        root.first,
        lower,
        root.cost,
        root.degree,
        len(proof.pivotal),
        len(proof.fixed),
        root.tree,
        lower == root.cost,
    )


def advise(manager, text, *, scope=""):
    """An atomic, read-only SDK projection for one pending request."""
    with manager._transaction():
        query = manager._question(text, scope)
        obs = manager._serve.observe(query)
        return schedule(manager._log.table, cutoff=manager._cutoff, target=(obs,))
