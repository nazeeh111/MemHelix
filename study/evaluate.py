"""Score only frozen controllers. This module never calls a fitting or acquisition routine."""

from __future__ import annotations

from dataclasses import asdict
from types import SimpleNamespace

from memhelix.evolution.gates import Reach
from memhelix.evolution.index import PROGRAMS, A, Index, Question
from memhelix.evolution.serving import Serving
from memhelix.evolution.weights import supervised

from .baselines import bm25, ridge_pick
from .data import (
    GROUPS,
    TEST,
    N,
    Trial,
    group_intents,
    intent_rows,
    norm,
    randomizer,
    sgd_pool,
    sgd_rows,
    unique,
)
from .instruments import meter, sizeof
from .studio import orders

BUDGETS = (1, 2, 4)
READERS = ("first", "plurality")
METRICS = (
    "n",
    "correct",
    "definite",
    "declined",
    "ambiguous",
    "emitted",
    "wrong_value",
    "no_source",
    "empty_target",
    "false_recall",
    "nonempty",
    "useful",
    "available",
    "available_correct",
    "kept_base",
    "kept",
    "wrong_replay",
    "fresh_correct",
    "fresh_gain",
    "conflict",
    "conflict_correct",
)


def unseen(root, task, histories):
    """Read the reserved partitions only from the scoring process, after training is closed."""
    if task == "studio":
        for h in histories:
            evidence, trials, _ = orders(h.index, "unseen", TEST, offset=h.last)
            yield evidence, trials
    elif task == "sgd":
        rows = sgd_pool(root, "evaluate")
        if len(rows) < N[task] * TEST:
            raise ValueError("insufficient evaluation dialogues")
        for h in histories:
            start = h.index * TEST
            evidence, trials, _ = sgd_rows(rows[start : start + TEST], offset=h.last, prefix="x")
            yield evidence, trials
    else:
        dev = intent_rows(root, task, "train")
        filtered = unique(intent_rows(root, task, "test"), (norm(v) for v, _ in dev))
        _, reps = GROUPS[task]
        groups = group_intents(task, unique(dev))
        for h in histories:
            g = h.index // reps
            labels = groups[g]
            if tuple(labels) != h.classes:
                raise ValueError("mismatched task partition")
            pool = [(v, y) for y in labels for v in filtered[y]]
            randomizer("later", task, g).shuffle(pool)
            chunk = pool[h.index % reps :: reps][:TEST]
            if len(chunk) < TEST:
                raise ValueError("insufficient unique test utterances")
            yield (
                (),
                tuple(
                    Trial(Question(f"x{i}", h.last + i + 1, v), y)
                    for i, (v, y) in enumerate(chunk)
                ),
            )


def deployment(index, policies, reader, old=None):
    initial = supervised().initial
    choices = tuple(tuple(map(int, v)) for v in policies)
    return Serving(SimpleNamespace(index=index, reader=reader), Reach(initial, (), choices), old)


def outcomes(v, policies):
    return {v.choices[int(p[v.state])] for p in policies}


def choose(v, policies):
    values = outcomes(v, policies)
    return next(iter(values)) if len(values) == 1 else None


def predict(index, obs, reader, stage, rule):
    state = obs.state
    for name, p in stage["policy"].items():
        yield name, obs.choices[int(p[state])]
    for program in range(A):
        yield "static_" + PROGRAMS[program], obs.choices[program]
    yield "bm25", bm25(index, obs.question, reader)
    baseline = stage["ridge"]
    picked = ridge_pick(obs, rule, baseline["weights"] if baseline["gain"] > 0 else None)
    yield "ridge", obs.choices[picked]
    yield "consistent", choose(obs, stage["possible"])
    yield "quarter", choose(obs, stage["quarter"])
    yield "unique_policy", choose(obs, stage["possible"]) if len(stage["possible"]) == 1 else None
    for method, data in stage["shortcut"].items():
        yield "partial_" + method, choose(obs, data["possible"])
    for method, steps in stage["trajectory"].items():
        for k in BUDGETS:
            yield f"{method}_{k}", choose(obs, steps[min(k, len(steps) - 1)]["p"])


def metrics(value, truth, fresh, old, available, conflict):
    emitted = value is not None and value != ""
    correct = value == truth
    has = bool(truth) and truth in available
    before = has and truth == old
    return (
        1,
        correct,
        value is not None,
        value == "",
        value is None,
        emitted,
        emitted and not correct,
        emitted and value not in available,
        not truth,
        emitted and not truth,
        bool(truth),
        bool(truth) and correct,
        has,
        has and correct,
        before,
        before and correct,
        value is not None and value != fresh,
        fresh == truth,
        int(fresh == truth) - int(correct),
        conflict,
        conflict and correct,
    )


def context(h, extra):
    active = {v.q.scope for v in h.learning}
    inputs = tuple(s for s in h.sources if s.scope in active)
    return inputs, Index((*inputs, *extra))


def score_task(h, extra, trials, receipt):
    """Precompute the unedited evidence once, with immutable per-query cutoffs."""
    rule = supervised()
    cost = {}
    inputs, raw = context(h, extra)
    old_index = Index(inputs)
    with meter(cost, "before"):
        originals = {r: [raw.observe(t.q, r) for t in trials] for r in READERS}
    result = {
        "task": h.task,
        "history": h.index,
        "seed": receipt["seed"],
        "clock": cost,
        "scenarios": {},
    }
    for case, stage in receipt["scenarios"].items():
        result["scenarios"][case] = score_case(
            inputs, old_index, originals, extra, trials, stage, rule
        )
    return result


def score_case(inputs, old_index, originals, extra, trials, stage, rule):
    cost = {}
    dead = set(stage["removed"])
    if not dead <= old_index.sources.keys():
        raise ValueError("intervention contains unavailable evidence")
    retained = tuple(s for s in inputs if s.uid not in dead)
    with meter(cost, "surviving_inputs"):
        index = Index(retained)
    with meter(cost, "initial_compile"):
        previous = deployment(old_index, stage["before"], "first")
    with meter(cost, "migration"):
        after = deployment(index, stage["possible"], "first", previous)
    with meter(cost, "recompile"):
        clean = deployment(index, stage["possible"], "first")
    if after.index.data != clean.index.data or after.index.scopes != clean.index.scopes:
        raise ValueError("incomplete representation migration")
    sizes = {"active": sizeof(after.index), "representations": sizeof(after.index.data)}
    with meter(cost, "ingest_later"):
        for item in extra:
            index.add(item)
        deployed = deployment(index, stage["possible"], "first", after)
    coverage = {}
    for reader in READERS:
        scores = {}
        for t, prior in zip(trials, originals[reader], strict=True):
            q = t.q
            with meter(cost, "observe_" + reader):
                obs = index.observe(q, reader)
            if reader == "first":
                prior_ns = cost.get("serve", [0, 0])[:2]
                with meter(cost, "serve"):
                    value = deployed.certify(q)["value"]
                cost.setdefault("latency", []).append(
                    [cost["serve"][i] - prior_ns[i] for i in range(2)]
                )
                if value != choose(obs, stage["possible"]):
                    raise ValueError("deployed answer differs from full index")
            with meter(cost, "comparators_" + reader):
                predictions = dict(predict(index, obs, reader, stage, rule))
            old = choose(prior, [stage["policy"]["retain"]])
            fresh = predictions["fresh"]
            available = {s.value for s in index.scopes.get(q.scope, {}).values() if s.at < q.at}
            for name, y in predictions.items():
                values = metrics(y, t.label, fresh, old, available, t.conflict)
                if (
                    name in ("consistent", "quarter", "unique_policy")
                    or name.rsplit("_", 1)[-1].isdigit()
                ):
                    if y is not None and y != fresh:
                        raise ValueError("false certification")
                if name not in scores:
                    scores[name] = [int(v) for v in values]
                else:
                    row = scores[name]
                    for i, v in enumerate(values):
                        row[i] += v
        coverage[reader] = scores
    return dict(scores=coverage, clock=cost, storage=sizes, migration=asdict(after.migration))
