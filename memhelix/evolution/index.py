"""Source-local index programs. Scores use no corpus statistics or previous policies."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable

from ..policy import terms

PROGRAMS = (
    "words",
    "trigrams",
    "phrases",
    "hybrid",
    "latest",
    "assertion",
    "result",
    "first",
    "decline",
)
A = len(PROGRAMS)
STATES = 8
K = 3
Hits = tuple[tuple[str, ...], ...]


@dataclass(frozen=True, slots=True)
class Evidence:
    uid: str
    at: int
    text: str
    value: str
    scope: str = ""
    role: str = "example"
    parents: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.uid or not self.text.strip() or not self.value.strip():
            raise ValueError("expected an evidence identifier, a cue and a nonempty action")
        if self.role not in {"example", "user", "offer", "result"}:
            raise ValueError("unknown evidence role")


@dataclass(frozen=True, slots=True)
class Question:
    uid: str
    at: int
    text: str
    scope: str = ""


@dataclass(frozen=True, slots=True)
class Observation:
    question: Question
    hits: Hits
    choices: tuple[str, ...]
    citations: tuple[str | None, ...]
    state: int

    def read(self, policy):
        j = policy[self.state]
        return self.choices[j], self.citations[j]


def features(text):
    words = terms(text)
    line = " " + " ".join(words) + " "
    return (
        frozenset(words),
        frozenset(line[i : i + 3] for i in range(len(line) - 2)),
        frozenset(zip(words, words[1:])),
    )


def overlap(left, right):
    """Quantized Dice coefficient. An empty intersection always scores zero."""
    return 2000 * len(left & right) // max(1, len(left) + len(right))


def read_list(ids, sources, reader):
    if not ids:
        return "", None
    if reader == "first":
        uid = ids[0]
    elif reader == "plurality":
        counts = Counter(sources[i].value for i in ids)
        uid = max(ids, key=lambda i: counts[sources[i].value])
    else:
        raise ValueError("unknown response model")
    return sources[uid].value, uid


def context(q, choices, hits, sources):
    """The two anchor lists are part of the state dependency, even when unused."""
    if q.scope:
        recent = hits[4]
        if not recent:
            return 4
        conflicting = len({sources[i].value for i in recent}) > 1
        return 4 + 2 * int(conflicting) + int(sources[recent[0]].role == "offer")
    return 2 * int(choices[0] == choices[1]) + int(len(terms(q.text)) > 5)


class Index:
    """Every representation is derived from a single live, cited evidence record."""

    def __init__(self, sources: Iterable[Evidence] = ()):
        self.sources = {}
        self.data = {}
        self.scopes = defaultdict(dict)
        self.children = defaultdict(set)
        for item in sources:
            self.add(item)

    def add(self, item):
        if item.uid in self.sources or any(
            p not in self.sources or self.sources[p].at >= item.at for p in item.parents
        ):
            raise ValueError("duplicate identifier or invalid evidence dependency")
        self.sources[item.uid] = item
        self.data[item.uid] = features(item.text)
        self.scopes[item.scope][item.uid] = item
        for p in item.parents:
            self.children[p].add(item.uid)

    def remove(self, ids):
        todo, dead = list(ids), set()
        while todo:
            uid = todo.pop()
            if uid not in self.sources:
                raise KeyError(uid)
            if uid not in dead:
                dead.add(uid)
                todo.extend(self.children.get(uid, ()))
        for uid in dead:
            item = self.sources.pop(uid)
            del self.data[uid], self.scopes[item.scope][uid]
            if not self.scopes[item.scope]:
                del self.scopes[item.scope]
            for p in item.parents:
                if p in self.children:
                    self.children[p].discard(uid)
                    if not self.children[p]:
                        del self.children[p]
            self.children.pop(uid, None)
        return dead

    def retrieve(self, q, programs=range(A), previous=None):
        """Refill selected lists at the decision's original cutoff, never at repair time."""
        active = set(programs)
        lists = list(previous or ((),) * A)
        rows = [[] for _ in PROGRAMS]
        local = active.intersection((0, 1, 2, 3))
        cue = features(q.text) if local else None
        word = bool(local & {0, 2, 3})
        char = bool(local & {1, 3})
        temporal = active.intersection((4, 5, 6, 7))
        for uid, s in self.scopes.get(q.scope, {}).items():
            if s.at >= q.at:
                continue
            if local:
                doc = self.data[uid]
                w = overlap(cue[0], doc[0]) if word else 0
                c = overlap(cue[1], doc[1]) if char else 0
                p = overlap(cue[2], doc[2]) if 2 in local else 0
                scores = (w, c, w + 2 * p, 2 * w + 3 * c)
                for j in local:
                    # An explicit scope is an exact entity/slot match. Lexical
                    # overlap then ranks eligible evidence, including zero-overlap
                    # ties. Unscoped search still requires a positive lexical score.
                    if scores[j] or q.scope:
                        rows[j].append((scores[j], s.at, uid))
            for j in temporal:
                if j == 5 and s.role not in {"user", "example"}:
                    continue
                if j == 6 and s.role != "result":
                    continue
                rows[j].append((0, -s.at if j == 7 else s.at, uid))
        for j in active:
            lists[j] = tuple(row[2] for row in sorted(rows[j], reverse=True)[:K])
        return tuple(lists)

    def observe(self, q, reader="first", programs=range(A), previous=None):
        hits = self.retrieve(q, programs, previous)
        choices, citations = zip(*(read_list(h, self.sources, reader) for h in hits))
        return Observation(q, hits, choices, citations, context(q, choices, hits, self.sources))
