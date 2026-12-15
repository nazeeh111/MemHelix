"""Retrieval and downstream extractive answering. The reader never sees gold labels."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .policy import MODEL_DIR, SYNONYMS, Card, Recipe, expand, terms

LIMIT = 3
INTENT = {
    "image": {"image", "photo", "color", "swatch", "picture", "hue", "shade", "colour"},
    "document": {"memo", "invoice", "brief", "document", "sheet", "pdf"},
    "task": {"task", "job", "ticket", "request"},
    "outcome": {"outcome", "confirmed", "result", "succeeded", "successful", "worked", "approved"},
}


def query_terms(question: str, recipe: Recipe):
    words = set(terms(question))
    return expand(words) if recipe.concepts else words


def score_card(q, card: Card, recipe: Recipe, now: int):
    common = q & card.keys
    if not common:
        return 0.0
    score = sum(0.78 if w.startswith("@") else 1.0 for w in common)
    score /= max(1, len(card.keys)) ** (0.32 if recipe.precision else 0.16)
    if recipe.facets and q & INTENT.get(card.source.kind, set()):
        score *= 1.4
    if recipe.recency:
        score *= 1 + 0.65 / (1.0 + 0.25 * max(0, now - card.source.at))
    if recipe.precision and len(q) > 1 and len(common) == 1:
        score *= 0.6
    return score


def rank(question, cards, recipe, now, rule="learned", limit=LIMIT):
    q = query_terms(question, recipe)
    if not q or not cards:
        return []
    if rule == "bm25":
        docs = [terms(c.source.title + " " + c.source.text) for c in cards]
        df = Counter(w for d in docs for w in q & set(d))
        avg = sum(map(len, docs)) / len(docs) or 1
        weights = {w: math.log(1 + (len(docs) - f + 0.5) / (f + 0.5)) for w, f in df.items()}
        scores = []
        for d in docs:
            freq = Counter(d)
            scores.append(
                sum(
                    weights[w] * freq[w] * 2.2 / (freq[w] + 1.2 * (0.25 + 0.75 * len(d) / avg))
                    for w in q & freq.keys()
                )
            )
    elif rule == "raw":
        scores = [len(q & c.keys) / math.sqrt(max(1, len(c.keys))) for c in cards]
    else:
        scores = [score_card(q, c, recipe, now) for c in cards]
    order = sorted(
        range(len(cards)), key=lambda i: (scores[i], cards[i].source.at, i), reverse=True
    )
    return [(cards[i], scores[i]) for i in order[:limit] if scores[i] > 0]


def reader_features(question, source, now):
    q = set(terms(question))
    s = set(terms(source.title + " " + source.text))
    a, b = expand(q), expand(s)
    overlap = len(a & b)
    numbers = {w for w in q if any(c.isdigit() for c in w)}
    names = q - SYNONYMS.keys() - {"confirmed", "shown", "current", "which", "dominant"}
    concepts = {w for w in a if w.startswith("@") and w not in {"@6", "@7", "@8", "@9"}}
    matched = len(concepts & b) / max(1, len(concepts))
    return (
        1.0,
        len(q & s) / max(1, len(q)),
        overlap / max(1, len(a)),
        min(1, overlap / 4),
        len(q & set(terms(source.title))) / max(1, len(q)),
        float(bool(q & INTENT.get(source.kind, set()))),
        float(bool(numbers) and not numbers <= s),
        len(names & s) / max(1, len(names)),
        matched,
        overlap / math.sqrt(max(1, len(b) * len(a))),
    )


def extract(question, source):
    """Quote a literal assignment, an image identifier, or a source sentence."""
    q = set(terms(question))
    if (
        source.image_id
        and q & {"image", "photo", "picture", "photograph"}
        and not (q & {"color", "hue", "colour", "shade", "tint", "pigment"})
    ):
        return source.image_id
    sentences = [s.strip() for s in re.split(r"\n|(?<=[.!?])\s+", source.text) if s.strip()]

    def quality(sentence):
        words = expand(terms(sentence))
        return (len(expand(q) & words) + 0.6 * ("=" in sentence)) / max(1, len(words)) ** 0.15

    sentence = max(sentences, key=quality, default=source.text)
    if "=" in sentence:
        return sentence.split("=", 1)[1].strip().rstrip(".")
    return re.sub(r"^(assistant|user(?: \([^)]*\))?|[^:\n]{1,30}):\s*", "", sentence).strip()


@dataclass(frozen=True)
class Reader:
    name: str
    weights: tuple[float, ...]
    threshold: float
    rank_weight: float
    interactions: bool = False

    def score(self, features, position):
        x = features
        if self.interactions:
            x = (
                *features,
                features[2] * features[4],
                features[3] * features[5],
                features[2] ** 2,
                features[9] ** 2,
                features[8] * features[9],
            )
        # Preserve an exact, multi-term literal match even when long-history
        # training rewards a sentence containing only part of the question.
        literal = float(features[1] == 1 and features[3] >= 0.5)
        return (
            sum(a * b for a, b in zip(self.weights, x, strict=True))
            + 1.5 * literal
            - position * self.rank_weight
        )

    def answer(self, question, hits, now, *, action=False):
        best = None
        for i, (card, _) in enumerate(hits):
            z = self.score(reader_features(question, card.source, now), i)
            if best is None or z > best[0]:
                best = (z, card.source)
        refs = [card.source.id for card, _ in hits]
        if best is None or best[0] < self.threshold:
            return {"answer": None, "source": None, "evidence": refs, "action": None}
        quote = extract(question, best[1])
        choice = {"operation": "select", "value": quote} if action and quote else None
        return {
            "answer": quote or None,
            "source": best[1].id if quote else None,
            "evidence": refs,
            "action": choice,
        }


@lru_cache(maxsize=2)
def get_reader(name="linear"):
    if name not in {"linear", "quadratic"}:
        raise ValueError("unknown reader")
    spec = json.loads(Path(MODEL_DIR / "readers.json").read_text())[name]
    return Reader(
        name, tuple(spec["weights"]), spec["threshold"], spec["rank_weight"], spec["interactions"]
    )
