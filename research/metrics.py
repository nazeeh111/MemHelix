"""Common scoring code. Questions and support IDs are accessed only after writing."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from statistics import mean

import numpy as np

from memhelix.policy import N_INPUT, PATCHES, PLANS, terms
from memhelix.reader import get_reader, rank


def normalize(text):
    return re.findall(r"[^\W_]+", (text or "").casefold())


def f1(predicted, gold):
    if gold is None:
        return float(predicted is None)
    a, b = normalize(predicted), normalize(gold)
    return 2 * sum((Counter(a) & Counter(b)).values()) / max(1, len(a) + len(b))


def evaluate_probe(q, result):
    ids = set(q.support)
    pred = result["answer"]
    if q.action:
        pred = result["action"]["value"] if result["action"] else None
    hit = bool(set(result["evidence"]) & ids)
    supported = bool(result["source"] in ids and pred)
    correct = (
        pred is None if q.gold is None else supported and normalize(pred) == normalize(q.gold)
    )
    unknown = q.gold is None
    missed = not unknown and pred is None
    reason = (
        "correct"
        if correct
        else "false_recall"
        if unknown
        else "retrieval"
        if not hit
        else "abstained"
        if missed
        else "wrong_source"
        if not supported
        else "extraction"
    )
    return {
        "n": 1,
        "correct": int(correct),
        "action": int(q.action),
        "action_ok": int(q.action and correct),
        "answer": int(not q.action),
        "answer_ok": int(not q.action and correct),
        "f1": f1(pred, q.gold),
        "positive": int(not unknown),
        "negative": int(unknown),
        "refused": int(unknown and pred is None),
        "false_abstain": int(missed),
        "responded": int(pred is not None),
        "unsupported": int(pred is not None and not supported),
        "hit": int(hit and not unknown),
        "supported": int(supported),
        "exact": int((normalize(pred) == normalize(q.gold)) if not unknown else pred is None),
        "abstain": int(pred is None),
        "error_" + reason: 1,
    }


def add_rates(total):
    row = dict(total)
    for name, top, bottom in (
        ("utility", "correct", "n"),
        ("token_f1", "f1", "n"),
        ("success", "action_ok", "action"),
        ("answer_accuracy", "answer_ok", "answer"),
        ("refusal", "refused", "negative"),
        ("false_abstention", "false_abstain", "positive"),
        ("unsupported_rate", "unsupported", "responded"),
        ("hit3", "hit", "positive"),
        ("abstention", "abstain", "n"),
        ("exact_rate", "exact", "n"),
    ):
        row[name] = (row.get(top, 0) / total[bottom]) if total.get(bottom, 0) else None
    return row


def build(m, h):
    cards = []
    for s in h.sessions:
        cards.extend(m.write(s.sources, cards))
    return cards


def evaluate(m, h, reader="linear", *, groups=False, diagnosis=False):
    cards = build(m, h)
    now = cards[-1].source.at + 1
    total, failures = Counter(), Counter()
    categories = defaultdict(Counter)
    source_map = {c.source.id: c for c in cards}
    answerer = get_reader(reader)
    for q in h.later:
        hits = rank(q.question, cards, m.recipe, now, m.rule)
        result = answerer.answer(q.question, hits, now, action=q.action)
        record = evaluate_probe(q, result)
        total.update(record)
        if groups:
            categories[q.group].update(record)
        if diagnosis and not record["correct"]:
            right = [source_map[uid] for uid in q.support if uid in source_map]
            failures["n"] += 1
            failures["action"] += int(q.action)
            failures["old"] += int(any(c.source.at < now / 2 for c in right))
            failures["image"] += int(any(c.source.kind == "image" for c in right))
            failures["sparse"] += int(any(c.plan in ("summary", "pointer") for c in right))
            failures["low_overlap"] += int(
                all(len(set(terms(q.question)) & c.keys) <= 1 for c in right)
            )
    if not total:
        raise ValueError("no probes")
    total["keys"] = sum(len(c.keys) for c in cards)
    total["cards"] = len(cards)
    total["index_bytes"] = sum(
        len(w.encode()) + len(c.source.id.encode()) for c in cards for w in c.keys
    )
    total["source_bytes"] = sum(len(c.source.text.encode()) for c in cards)
    total["evidence_words"] = sum(len(c.source.text.split()) for c in cards)
    total.update({"plan_" + p: sum(c.plan == p for c in cards) for p in PLANS})
    result = add_rates(total)
    if groups:
        result["by_group"] = {k: dict(v) for k, v in sorted(categories.items())}
    if diagnosis:
        n = max(1, failures["n"])
        result["diagnosis"] = (
            [failures[k] / n for k in ("old", "image", "sparse", "low_overlap", "action")]
            + [
                total[k] / n
                for k in (
                    "error_false_recall",
                    "error_retrieval",
                    "error_abstained",
                    "error_wrong_source",
                    "error_extraction",
                )
            ]
            + [1 - result["utility"], result["abstention"]]
            + [float(getattr(m.recipe, p)) for p in PATCHES]
        )
        assert len(result["diagnosis"]) == N_INPUT
    return result


def validation(m, histories, public=False):
    rows = [evaluate(m, h) for h in histories]
    key = "token_f1" if public else "utility"
    return {
        k: mean(r[k] for r in rows if r[k] is not None)
        for k in [key, "answer_accuracy", "success", "unsupported_rate", "hit3"]
        if any(r[k] is not None for r in rows)
    }


def paired(a, b, *, n=4000, seed=146):
    """Crossed bootstrap. Axis zero is training seed, axis one is independent history."""
    delta = np.asarray(a, float) - np.asarray(b, float)
    if delta.ndim != 2 or not np.all(np.isfinite(delta)):
        raise ValueError("expected a complete finite seed by history matrix")
    rng = np.random.default_rng(seed)
    seeds, users = delta.shape
    i = rng.integers(seeds, size=(n, seeds, 1))
    j = rng.integers(users, size=(n, 1, users))
    draws = delta[i, j].mean(axis=(1, 2))
    lo, hi = np.quantile(draws, (0.025, 0.975))
    return {
        "mean": float(delta.mean()),
        "lo": float(lo),
        "hi": float(hi),
        "seed_sd": float(delta.mean(axis=1).std(ddof=1)) if seeds > 1 else None,
        "history_sd": float(delta.mean(axis=0).std(ddof=1)) if users > 1 else None,
        "seeds": seeds,
        "histories": users,
        "draws": n,
    }
