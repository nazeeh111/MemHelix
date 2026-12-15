"""Shared executable representation grammar and an open, two-head write policy."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

import numpy as np

KINDS = ("chat", "image", "document", "task", "outcome")
PLANS = ("pointer", "summary", "full", "detail")
PATCHES = ("concepts", "facets", "recency", "precision", "replay", "contrast")
N_INPUT, HIDDEN = 18, 24
MODEL_DIR = Path(__file__).with_name("models")
STOP = frozenset(
    "a an the to for of or and it is what in on at as with that this was were me my i "
    "do does did how which who when where from please tell you your our can should would "
    "could has have be had about by are there its they their he she his her user assistant".split()
)
GROUPS = (
    "color colour hue shade tint swatch pigment",
    "dispatch ship send forward deliver route courier carrier shipping delivery service",
    "folder directory archive binder filing cabinet location file",
    "venue place site building hall room meeting location",
    "deadline cutoff due finish date",
    "status result outcome completed worked succeeded successful approved confirmation",
    "image photo picture photograph graphic sample visual shown",
    "document pdf note memo brief report invoice sheet",
    "task action job ticket request order",
    "choose use select pick preferred preference prefer",
    "code identifier reference number id label",
    "platform bay station gate dock stop terminal",
    "owner lead coordinator contact manager responsible",
    "appointment reservation booking schedule",
    "badge pass card permit",
)
SYNONYMS = {word: "@" + str(i) for i, group in enumerate(GROUPS) for word in group.split()}


def terms(text: str) -> tuple[str, ...]:
    return tuple(w for w in re.findall(r"[^\W_]+", text.casefold()) if w not in STOP)


def expand(words):
    return set(words) | {SYNONYMS[w] for w in words if w in SYNONYMS}


def digest(obj) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


@dataclass(frozen=True)
class Recipe:
    concepts: bool = False
    facets: bool = False
    recency: bool = False
    precision: bool = False
    replay: bool = False
    contrast: bool = False

    def __post_init__(self):
        if any(type(getattr(self, f.name)) is not bool for f in fields(self)):
            raise ValueError("revision flags must be booleans")

    def with_patch(self, name: str):
        if name not in PATCHES or getattr(self, name):
            raise ValueError("unknown or already installed patch")
        return replace(self, **{name: True})


@dataclass(frozen=True, slots=True)
class Source:
    id: str
    kind: str
    text: str
    at: int
    title: str = ""
    image_id: str = ""
    updated: bool = False

    def __post_init__(self):
        if self.kind not in KINDS or type(self.at) is not int or self.at < 0:
            raise ValueError("invalid source kind or clock")
        if not self.text.strip():
            raise ValueError("empty evidence")


@dataclass(frozen=True, slots=True)
class Card:
    source: Source
    plan: str
    keys: frozenset[str]


def projection(source: Source, plan: str, recipe: Recipe) -> Card:
    """Do not let generated terms become answer text."""
    words = terms(source.text)
    head = terms(source.title)
    if plan == "pointer":
        chosen = head[:2] + words[:2]
    elif plan == "summary":
        chosen = head + words[:6] + tuple(w for w in words if any(c.isdigit() for c in w))
    elif plan == "detail":
        chosen = head + words[-14:] + tuple(w for w in words if len(w) >= 9)
    elif plan == "full":
        chosen = head + words
    else:
        raise ValueError("invalid plan")
    keys = set(chosen)
    if recipe.facets:
        keys.add(source.kind)
        if source.image_id:
            keys.update(terms(source.image_id))
            keys.add("image")
        if source.kind in {"task", "image", "outcome", "document"}:
            keys.update(words[-4:])
    if recipe.concepts:
        keys = expand(keys)
    return Card(source, plan, frozenset(keys))


def state_features(source: Source, n: int, seen: set[str], last: int) -> np.ndarray:
    """Inputs are available before the write. No question, labels or user identifiers."""
    words = terms(source.text)
    unique = set(words)
    nwords = max(1, len(words))
    return np.array(
        [
            *(float(source.kind == k) for k in KINDS),
            min(1, n / 64),
            min(1, max(0, source.at - last) / 8),
            min(1, len(words) / 90),
            len(unique) / nwords,
            len(unique & seen) / max(1, len(unique)),
            min(1, len(terms(source.title)) / 6),
            float(bool(source.image_id)),
            float(source.updated),
            float("=" in source.text),
            float("?" in source.text),
            min(1, sum(w.isdigit() for w in words) / 4),
            float(bool(unique & {"changed", "now", "instead", "update", "new", "corrected"})),
            float(bool(unique & {"like", "love", "prefer", "want", "need", "always"})),
        ],
        dtype=np.float64,
    )


def batch_features(sources: list[Source], prefix: list[Card]) -> np.ndarray:
    seen = set().union(*(c.keys for c in prefix))
    last = max((c.source.at for c in prefix), default=0)
    return np.array([state_features(s, len(prefix), seen, last) for s in sources]).reshape(
        -1, N_INPUT
    )


def softmax(z):
    p = np.exp(z - z.max(axis=-1, keepdims=True))
    return p / p.sum(axis=-1, keepdims=True)


class Manager:
    """Tanh shared trunk with categorical plan and executable revision heads."""

    shapes = {
        "w": (N_INPUT, HIDDEN),
        "b": (HIDDEN,),
        "write": (HIDDEN, len(PLANS)),
        "write_b": (len(PLANS),),
        "revise": (HIDDEN, len(PATCHES)),
        "revise_b": (len(PATCHES),),
    }

    def __init__(self, weights, recipe=Recipe(), rule="learned"):
        if rule not in {"learned", "raw", "bm25", "heuristic", "full"}:
            raise ValueError("unknown manager type")
        self.weights = {k: np.array(v, dtype=np.float64, copy=True) for k, v in weights.items()}
        if set(weights) != set(self.shapes) or any(
            v.shape != self.shapes[k] or not np.all(np.isfinite(v)) or np.max(abs(v)) > 1000
            for k, v in self.weights.items()
        ):
            raise ValueError("invalid model weights")
        self.recipe = recipe
        self.rule = rule

    @classmethod
    def random(cls, seed=11):
        rng = np.random.default_rng(seed)
        return cls(
            {
                k: (
                    rng.normal(0, math.sqrt(2 / (sum(shape))), shape)
                    if len(shape) > 1
                    else np.zeros(shape)
                )
                for k, shape in cls.shapes.items()
            }
        )

    @classmethod
    def from_data(cls, data):
        if set(data) != {"version", "rule", "recipe", "weights"} or data["version"] != 1:
            raise ValueError("incompatible manager")
        return cls(data["weights"], Recipe(**data["recipe"]), data["rule"])

    @classmethod
    def load(cls, path=None):
        return cls.from_data(json.loads(Path(path or MODEL_DIR / "manager.json").read_text()))

    def dump(self):
        return {
            "version": 1,
            "recipe": asdict(self.recipe),
            "rule": self.rule,
            "weights": {k: v.tolist() for k, v in self.weights.items()},
        }

    def clone(self, recipe=None, rule=None):
        return Manager(self.weights, recipe or self.recipe, rule or self.rule)

    def forward(self, x, head="write"):
        w = self.weights
        h = np.tanh(x @ w["w"] + w["b"])
        return h, softmax(h @ w[head] + w[head + "_b"])

    def decisions(self, x):
        if self.rule in {"raw", "bm25", "full"}:
            return np.full(len(x), 2, dtype=int)
        if self.rule == "heuristic":
            return np.where(x[:, 1] + x[:, 2] + x[:, 4] > 0, 3, 1)
        return self.forward(x)[1].argmax(axis=1)

    def write(self, sources: list[Source], prefix: list[Card]):
        actions = self.decisions(batch_features(sources, prefix))
        return [projection(s, PLANS[a], self.recipe) for s, a in zip(sources, actions)]

    def propose(self, report, exclude=()):
        x = np.asarray(report, dtype=np.float64)
        if x.shape != (N_INPUT,) or not np.isfinite(x).all():
            raise ValueError("invalid diagnosis")
        probs = self.forward(x[None, :], "revise")[1][0]
        order = np.argsort(-probs, kind="stable")
        for i in order:
            patch = PATCHES[i]
            if patch not in exclude and not getattr(self.recipe, patch):
                return patch, dict(zip(PATCHES, probs.tolist()))
        raise ValueError("no unused revisions")
