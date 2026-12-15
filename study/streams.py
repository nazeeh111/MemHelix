"""Fixed logging, timed labels, removal interventions and full-information controls."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

import numpy as np

from memhelix.evolution.index import STATES, A
from memhelix.evolution.repair import Ledger, Lesson

from .data import BLOCK, EPOCHS, randomizer

SCENARIOS = ("random", "influence", "uncited")


def order(h, seed):
    """Shuffle independent sessions, preserving all within-dialogue time differences."""
    trials = list(h.learning)
    randomizer("order", h.task, h.index, seed).shuffle(trials)
    if h.task not in ("sgd", "studio"):
        return h.sources, [
            replace(t, q=replace(t.q, at=old.q.at)) for t, old in zip(trials, h.learning)
        ]
    scopes = defaultdict(list)
    for source in h.sources:
        scopes[source.scope].append(source)
    data, reordered, now = [], [], 0
    for trial in trials:
        records = scopes[trial.q.scope]
        shift = now + 1 - min(s.at for s in records)
        data.extend(replace(s, at=s.at + shift) for s in records)
        q = replace(trial.q, at=trial.q.at + shift)
        reordered.append(replace(trial, q=q))
        now = q.at + 1
    return data, reordered


def logging(h, seed, rule):
    sources, trials = order(h, seed)
    log = Ledger(sources, rule, EPOCHS)
    labels = {}
    for i, trial in enumerate(trials):
        q = trial.q
        epoch, offset = divmod(i, 2 * BLOCK)
        if offset < BLOCK:
            log.add(Lesson(q, epoch, "fit", q.at + 1, trial.label))
        else:
            # Fixed behavior. Save a success bit with lineage to the actual cited input.
            obs = log.index.observe(q)
            y, source = obs.read(rule.initial)
            hit = y == trial.label
            parents = (source,) if source is not None else ()
            log.add(
                Lesson(q, epoch, "gate", q.at + 1, y if hit else None, None if hit else y, parents)
            )
            labels[q.uid] = trial.label
    return log, labels


def withdrawals(log, task, h, seed):
    """Labels, promotional wins and later performance are unavailable to this selection."""
    ids = sorted(log.index.sources)
    rng = randomizer("withdraw", task, h, seed)
    rng.shuffle(ids)
    n = (len(ids) + 9) // 10
    logged = log.table.rule.initial
    shown = {o.read(logged)[1] for o in log.observations.values()}
    # Count distinct decisions for which the source supplies some program's first answer.
    weight = defaultdict(int)
    for obs in log.observations.values():
        for uid in set(obs.citations) - {None}:
            weight[uid] += 1
    high = sorted(ids, key=lambda uid: -weight[uid])
    unused = [uid for uid in high if uid not in shown and weight[uid] > 0]
    return {"random": ids[:n], "influence": high[:n], "uncited": unused[:n]}


def complete(stats, labels):
    """Evaluator only. All retained development judgments are independently supplied."""
    full = stats.copy()
    for uid, v in stats.rows.items():
        if v.split == "gate":
            if v.known is not None and v.known != labels[uid] or v.excluded == labels[uid]:
                raise ValueError("inconsistent behavior reward")
            if v.known is None:
                full.replace(replace(v, known=labels[uid], excluded=None))
    return full


def full_log(log, labels):
    """Rebuild from inputs and retained, fully observed labels only."""
    rebuilt = Ledger(log.index.sources.values(), log.table.rule, len(log.table.counts), log.reader)
    for v in log.lessons.values():
        if v.split == "gate":
            v = replace(v, known=labels[v.uid], excluded=None)
        rebuilt.add(v)
    return rebuilt


def as_digits(policy):
    if A > 10:
        raise ValueError("policy serialization uses one digit per program")
    return "".join(map(str, policy))


def singleton(reach):
    if len(reach.final) != 1:
        raise ValueError("expected a uniquely resolved policy")
    return reach.final[0]


def compare(stats):
    """Equal-label controls. All see the same fit rows, including the last batch."""
    rule = stats.rule
    fitted = stats.returns.sum(0)
    all_states = replace(rule, edits=STATES)
    one = all_states.propose(rule.initial, fitted)
    delta = sum(
        v.difference(rule.initial[v.state], one[v.state])[0]
        for v in stats.rows.values()
        if v.split == "gate"
    )
    # Constant program learned from the same fit data, one comparison against its prior.
    fixed = int(np.argmax(np.asarray(rule.prior).sum(0)))
    choice = int(np.argmax(np.asarray(rule.prior).sum(0) + rule.scale * fitted.sum(0)))
    benefit = sum(v.difference(fixed, choice)[0] for v in stats.rows.values() if v.split == "gate")
    return {
        "supervised": rule.initial,
        "one_pass": one if delta > 0 else rule.initial,
        "fixed_proposer": singleton(stats.solve(strategy="fixed_proposer")),
        "fixed_harness": (choice if benefit > 0 else fixed,) * STATES,
        "unvalidated": one,
        "first_round": singleton(stats.solve(strategy="once")),
    }


def shortcut(old, new, old_path, dead, kind):
    """Deliberately incomplete caches. Replace a whole row whenever they notice a change."""
    stats = old.table.copy()
    for uid in old.lessons.keys() - new.lessons.keys():
        stats.remove(uid)
    n = 0
    if kind == "direct":
        return stats, n
    for uid, v in new.lessons.items():
        obs = old.observations[uid]
        if kind == "cited":
            affected = obs.read(old.table.rule.initial)[1] in dead
        elif kind == "tested":
            (edge,) = old_path.layers[v.epoch]
            arms = {edge.parent[obs.state], edge.proposal[obs.state]}
            arms.update((4,) if obs.question.scope else (0, 1))
            affected = any(dead.intersection(obs.hits[j]) for j in arms)
        else:
            raise ValueError("unknown shortcut")
        if affected:
            stats.replace(v.ballot(new.index.observe(obs.question)))
            n += 1
    return stats, n


def equal(left, right):
    return (
        left.rows == right.rows
        and np.array_equal(left.counts, right.counts)
        and np.array_equal(left.returns, right.returns)
        and np.array_equal(left.bounds, right.bounds)
    )
