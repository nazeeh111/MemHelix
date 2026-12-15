"""Separate prequential experiment. No parameters or memories cross a user boundary."""

from __future__ import annotations

import random
from collections import Counter, defaultdict

from memhelix.policy import Source
from memhelix.reader import get_reader, rank

from .population import seed_for

HORIZON = 14
DELAY = 2


def stream(namespace, user):
    rng = random.Random(seed_for(f"stream-{namespace}-{user}"))
    first = rng.randrange(2)
    switching = user % 2 == 1
    for step in range(HORIZON):
        ref = rng.randrange(100000, 999999)
        desired = first ^ int(switching and step >= HORIZON // 2)
        order = [0, 1]
        rng.shuffle(order)
        sources = tuple(
            Source(
                f"{step}.{i}",
                ("chat", "document")[i],
                f"Parcel {ref} courier = {('North', 'South')[i]}-{ref}",
                step + 1,
            )
            for i in order
        )
        yield sources, f"Parcel {ref} courier?", desired


def prequential(manager, observations, adaptive):
    """Outcome labels stay inside the environment until the choice is recorded."""
    reader = get_reader()
    stats, pending = Counter(), defaultdict(list)
    bank, trace = [], []
    success = {"chat": 0.0, "document": 0.0}
    for t, (sources, question, hidden) in enumerate(observations, 1):
        for kind, correct, issued in pending.pop(t, []):
            if issued + DELAY > t:
                raise ValueError("future feedback")
            stats["available_signals"] += 1
            if adaptive:
                success[kind] += 1 if correct else -1
        for kind in success:
            success[kind] *= 0.65
        bank.extend(manager.write(sources, bank))
        hits = rank(question, bank, manager.recipe, t, manager.rule)
        # A user-specific trust adjustment to retrieval; downstream weights are untouched.
        if adaptive:
            hits.sort(key=lambda item: item[1] + 0.55 * success[item[0].source.kind], reverse=True)
        answer = reader.answer(question, hits, t, action=True)
        selected = next((c.source for c, _ in hits if c.source.id == answer["source"]), None)
        choice = answer["action"]["value"] if answer["action"] else None
        trace.append((answer["source"], choice, stats["available_signals"]))
        (target,) = [s for s in sources if s.id == f"{t - 1}.{hidden}"]
        correct = choice == target.text.split(" = ")[1] and answer["source"] == target.id
        if selected is not None:
            pending[t + DELAY].append((selected.kind, correct, t))
        stats["n"] += 1
        stats["correct"] += int(correct)
        stats["first" if t <= HORIZON // 2 else "second"] += int(correct)
        stats["abstain"] += int(choice is None)
        stats["unsupported"] += int(choice is not None and selected not in sources)
    stats["pending"] = sum(map(len, pending.values()))
    return {"utility": stats["correct"] / stats["n"], **dict(stats)}, trace
