"""A separate sensitivity analysis for tasks with several potentially successful actions.

Only an independently measured reward bit is evidence. The unknowns here are
formal possibilities. No request, intervention or grading action is executed.
"""

from __future__ import annotations

from dataclasses import dataclass

from .evolution.coupling import Dependence
from .evolution.gates import Ballot, Rule, Tables
from .strategy import schedule


@dataclass(frozen=True)
class Feedback:
    """Program actions at issue time, with the observed bits for this one request."""

    uid: str
    epoch: int
    split: str
    state: int
    choices: tuple[str, ...]
    observed: tuple[tuple[str, bool], ...]


class BinaryReplay:
    """Apply the same promotion rule to independently completable action rewards.

    Input rows must already be reconstructed from the surviving sources. To
    change validity, rebuild this ephemeral analysis on the new live inputs.
    """

    def __init__(self, rule: Rule, epochs: int, rows):
        self.table = Tables(rule, epochs)
        self.origin = {}
        seen = set()
        for i, row in enumerate(rows):
            if not row.uid or row.uid in seen:
                raise ValueError("each request must be distinct")
            seen.add(row.uid)
            actions = tuple(dict.fromkeys(row.choices))
            measured = dict(row.observed)
            if (
                not actions
                or any(not isinstance(a, str) for a in actions)
                or len(measured) != len(row.observed)
                or any(not isinstance(k, str) or type(y) is not bool for k, y in row.observed)
            ):
                raise ValueError("expected at most one measured Boolean per action")
            if row.split == "fit" and set(actions) - measured.keys():
                raise ValueError("the proposal stream requires all fit rewards")
            for j, a in enumerate(actions):
                key = f"{i}.{j}"
                self.origin[key] = (row.uid, a)
                # Only the matching action can get credit on this coordinate.
                # A miss and an unknown are different observations.
                choices = tuple("match" if y == a else "skip" for y in row.choices)
                label = ("match" if measured[a] else "none") if a in measured else None
                blocked = "skip" if label is None else None
                self.table.add(
                    Ballot(key, row.epoch, row.split, row.state, choices, label, blocked)
                )

    def policies(self, cutoff=None):
        return self.table.solve(cutoff).final

    def budget(self, *, target=None, cutoff=None):
        """Unit is one independent bit. This need not be physically obtainable."""
        bound = schedule(self.table, cutoff=cutoff, target=target)
        return self.origin.get(bound.ask), bound

    def witnesses(self, uid, action, *, target=None, cutoff=None):
        """Return hypothetical assignments, leaving measured outcomes out of the display."""
        item = next((k for k, v in self.origin.items() if v == (uid, action)), None)
        if item is None:
            raise KeyError("action outside reconstructed outputs")
        reach = self.table.solve(cutoff)
        proof = Dependence(self.table, reach, target)
        return tuple(
            (
                p,
                {
                    self.origin[k]: value == "match"
                    for k, value in world.items()
                    if self.table.rows[k].known is None
                },
            )
            for p, world in proof.witness(item)
        )
