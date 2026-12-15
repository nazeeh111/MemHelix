"""A live set of labeled decisions and their program-specific retrieval dependencies."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace

from .gates import Ballot, Rule, Tables
from .index import STATES, A, Index, Observation, Question


@dataclass(frozen=True, slots=True)
class Lesson:
    """One fixed external observation, with its own independently removable provenance."""

    question: Question
    epoch: int
    split: str
    delivered: int
    known: str | None
    excluded: str | None = None
    parents: tuple[str, ...] = ()

    def __post_init__(self):
        if self.delivered <= self.question.at:
            raise ValueError("feedback must arrive after the request")
        if not self.question.uid or self.split not in {"fit", "gate"} or self.epoch < 0:
            raise ValueError("invalid lesson identity")
        if self.known is not None and self.excluded is not None:
            raise ValueError("conflicting observation types")

    @property
    def uid(self):
        return self.question.uid

    def ballot(self, obs: Observation):
        if self.question != obs.question:
            raise ValueError("wrong observation")
        return Ballot(
            self.uid, self.epoch, self.split, obs.state, obs.choices, self.known, self.excluded
        )


@dataclass(frozen=True)
class Work:
    removed: int
    direct_lessons: int
    refreshed_rows: int
    lists: int
    changed_states: int
    changed_choices: int


class Ledger:
    """No past-policy decisions, logits, answer caches or global feature statistics are inputs."""

    def __init__(self, sources, rule: Rule, epochs: int, reader="first"):
        if len(rule.prior) != STATES or len(rule.prior[0]) != A:
            raise ValueError("wrong retrieval alphabet")
        if reader not in ("first", "plurality"):
            raise ValueError("unknown reader")
        self.index = Index(sources)
        self.reader = reader
        self.table = Tables(rule, epochs)
        self.observations = {}
        self.lessons = {}
        self.reverse = defaultdict(set)
        self.dependencies = defaultdict(set)

    def copy(self):
        """Clone mutable maps. The entries, features, weights and observations are immutable."""
        other = object.__new__(type(self))
        other.reader = self.reader
        other.index = Index()
        other.index.sources = self.index.sources.copy()
        other.index.data = self.index.data.copy()
        other.index.scopes = defaultdict(dict, {k: v.copy() for k, v in self.index.scopes.items()})
        other.index.children = defaultdict(
            set, {k: v.copy() for k, v in self.index.children.items()}
        )
        other.table = self.table.copy()
        other.observations = self.observations.copy()
        other.lessons = self.lessons.copy()
        other.reverse = defaultdict(set, {k: v.copy() for k, v in self.reverse.items()})
        other.dependencies = defaultdict(set, {k: v.copy() for k, v in self.dependencies.items()})
        return other

    def _link(self, obs):
        self.observations[obs.question.uid] = obs
        for j, hits in enumerate(obs.hits):
            for source in hits:
                self.reverse[source].add((obs.question.uid, j))

    def _unlink(self, uid):
        obs = self.observations.pop(uid)
        for j, hits in enumerate(obs.hits):
            for source in hits:
                self.reverse[source].remove((uid, j))
                if not self.reverse[source]:
                    del self.reverse[source]
        return obs

    def add(self, lesson):
        if any(
            i not in self.index.sources or self.index.sources[i].at > lesson.delivered
            for i in lesson.parents
        ):
            raise ValueError("unavailable receipt dependency")
        view = self.index.observe(lesson.question, self.reader)
        self.table.add(lesson.ballot(view))
        self.lessons[lesson.uid] = lesson
        self._link(view)
        for p in lesson.parents:
            self.dependencies[p].add(lesson.uid)

    def forget_lesson(self, uid):
        lesson = self.lessons.pop(uid)
        for p in lesson.parents:
            self.dependencies[p].remove(uid)
            if not self.dependencies[p]:
                del self.dependencies[p]
        self._unlink(uid)
        self.table.remove(uid)

    def revise_label(self, uid, answer, *, at, parents=()):
        old = self.lessons[uid]
        if at < old.delivered or (old.excluded is not None and answer == old.excluded):
            raise ValueError("inconsistent adjudication")
        if old.known is not None and old.known != answer:
            raise ValueError("withdraw the earlier feedback before replacing a known label")
        if set(parents) - self.index.sources.keys() or any(
            self.index.sources[p].at > at for p in parents
        ):
            raise ValueError("unavailable adjudication source")
        new_parents = tuple(dict.fromkeys((*old.parents, *parents)))
        new = replace(old, known=answer, excluded=None, delivered=at, parents=new_parents)
        self.table.replace(new.ballot(self.observations[uid]))
        self.lessons[uid] = new
        for p in new_parents:
            self.dependencies[p].add(uid)

    def full(self):
        """Independent reconstruction with no retrieval, vote, or policy state copied."""
        new = Ledger(
            self.index.sources.values(), self.table.rule, len(self.table.counts), self.reader
        )
        for lesson in self.lessons.values():
            new.add(lesson)
        return new

    def retract(self, sources=(), lessons=(), *, mode="lists"):
        if mode not in ("lists", "query", "suffix"):
            raise ValueError("unknown repair strategy")
        ids, remove = set(sources), set(lessons)
        if remove - self.lessons.keys():
            raise KeyError("no such lesson")
        first = min((self.index.sources[i].at for i in ids), default=None)
        dead = self.index.remove(ids)
        for uid in dead:
            remove.update(self.dependencies.get(uid, ()))
        for uid in sorted(remove):
            self.forget_lesson(uid)
        affected = defaultdict(set)
        for uid in dead:
            for event, j in self.reverse.get(uid, ()):
                affected[event].add(j)
        if mode == "suffix" and first is not None:
            for uid, lesson in self.lessons.items():
                if lesson.question.at > first:
                    affected[uid] = set(range(A))
        lists = states = choices = 0
        for uid in sorted(affected):
            changed = affected[uid] if mode == "lists" else tuple(range(A))
            old = self._unlink(uid)
            obs = self.index.observe(old.question, self.reader, changed, old.hits)
            # Recompute the entire ballot. Even unaffected outputs can change state bucket.
            self.table.replace(self.lessons[uid].ballot(obs))
            self._link(obs)
            lists += len(changed)
            states += int(old.state != obs.state)
            choices += sum(a != b for a, b in zip(old.choices, obs.choices, strict=True))
        return Work(len(dead), len(remove), len(affected), lists, states, choices)

    def validate(self):
        other = self.full()
        if (
            self.observations != other.observations
            or self.table.rows != other.table.rows
            or self.reverse != other.reverse
            or self.dependencies != other.dependencies
            or self.index.data != other.index.data
            or self.index.scopes != other.index.scopes
            or self.index.children != other.index.children
            or not (other.table.returns == self.table.returns).all()
            or not (other.table.counts == self.table.counts).all()
            or not (other.table.bounds == self.table.bounds).all()
            or self.table.solve() != other.table.solve()
        ):
            raise ValueError("a clean replay differs")
        return True
