"""Post-study validation ablation, with a separate fit lock before scoring.

No tuning. Both branches receive identical inputs and fit returns. This
compares accepting the sequential proposals with requiring a positive margin.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import multiprocessing
import time
from pathlib import Path

import numpy as np

from memhelix.evolution.index import Index
from memhelix.evolution.weights import supervised

from . import retail, retail_data, seal
from .data import SEEDS
from .evaluate import choose, context
from .matched import verified
from .run import inputs, peak
from .streams import as_digits, compare, complete, logging, singleton

SOURCE = Path("evidence")
SETS = ("primary", "dated")
PAIRS = {"sequential": ("fresh", "always"), "pooled": ("one_pass", "unvalidated")}
CONTROLS = ("fresh", "one_pass", "unvalidated")
OUTCOMES = ("n", "correct", "nonempty", "useful", "declined", "false_recall")


def specification():
    return seal.digest(
        [
            retail.contract(),
            seal.sha(Path(__file__).read_bytes()),
            seal.sha(Path("docs/validation-control.md").read_bytes()),
            seal.sha((SOURCE / "adapt.json.gz").read_bytes()),
            json.loads(retail.LOCK.read_bytes())["result"],
        ]
    )


def always(rule, batches):
    """Neither proposals nor promotion have access to validation labels."""
    policy = rule.initial
    path = [as_digits(policy)]
    total = np.zeros_like(rule.prior, dtype=np.int64)
    for returns in batches:
        total += returns
        policy = rule.propose(policy, total)
        path.append(as_digits(policy))
    return path


def fit(log, labels, dead, recorded):
    current = log.copy()
    current.retract(dead)
    path = always(current.table.rule, current.table.returns)
    truth = complete(current.table, labels)
    validated = [as_digits(singleton(truth.solve(t))) for t in range(len(path))]
    previous = recorded["policy"]
    controls = compare(truth)
    if validated[-1] != previous["fresh"] or any(
        as_digits(controls[k]) != previous[k] for k in CONTROLS[1:]
    ):
        raise ValueError("original controllers did not reproduce")
    if "truth_path" in recorded and validated != recorded["truth_path"]:
        raise ValueError("different original promotion history")
    return {"always": path, "validated": validated}


def score(index, requests, recorded, ablation):
    policies = {k: recorded["policy"][k] for k in CONTROLS}
    policies["always"] = ablation["always"][-1]
    predictions = {k: [] for k in policies}
    for trial in requests:
        obs = index.observe(trial.q)
        for name, p in policies.items():
            value = choose(obs, [p])
            if value is None:
                raise ValueError("unresolved deterministic action")
            predictions[name].append(value)
    labels = [t.label for t in requests]
    rows = {}
    for k, answers in predictions.items():
        rows[k] = dict(
            n=len(labels),
            correct=sum(a == y for a, y in zip(answers, labels, strict=True)),
            nonempty=sum(bool(y) for y in labels),
            useful=sum(a == y and bool(y) for a, y in zip(answers, labels, strict=True)),
            declined=answers.count(""),
            false_recall=sum(bool(a) and not y for a, y in zip(answers, labels, strict=True)),
        )
    compare_actions = {}
    for name, (yes, no) in PAIRS.items():
        compare_actions[name] = {
            "actions": sum(a != b for a, b in zip(predictions[yes], predictions[no], strict=True)),
            "policy": int(policies[yes] != policies[no]),
        }
    return dict(scores=rows, different=compare_actions)


def job(target, stamp, key, history, recorded, fitted=None, extra=None, later=None):
    started, cpu = time.perf_counter(), time.process_time()
    if key[0] == "dated":
        if fitted is None:
            log, labels = retail.ledger(history)
        elif later and min(r.q.at for r in later) <= max(
            r.q.at + 1 for _, gate in history.rounds for r in gate
        ):
            raise ValueError("time conflict")
        if len(recorded) != len(history.rounds):
            raise ValueError("incomplete removal coverage")
        sources = history.sources
        removals = [retail.retirement(history, r["day"]) for r in recorded]
    else:
        if fitted is None:
            log, labels = logging(history, key[2], supervised())
        else:
            sources = context(history, extra)[1].sources.values()
        removals = [set(recorded[0]["removed"])]
    cases = []
    for i, (previous, dead) in enumerate(zip(recorded, removals, strict=True)):
        if fitted is None:
            cases.append(fit(log, labels, dead, previous))
        elif later:
            live = Index(s for s in sources if s.uid not in dead)
            cases.append(score(live, later, previous, fitted[i]))
    row = dict(
        key=key,
        cases=cases,
        runtime=dict(
            cpu=time.process_time() - cpu, wall=time.perf_counter() - started, peak=peak()
        ),
    )
    seal.pack(dict(stamp=stamp, row=row), target)
    return key


def parents(which):
    previous = {}
    if which == "primary":
        for row in verified(SOURCE, "adapt")["records"]:
            s = row["scenarios"]["random"]
            previous[seal.key(row)] = [{k: s[k] for k in ("removed", "policy", "truth_path")}]
        if list(previous) != seal.keys("adapt"):
            raise ValueError("archived training keys")
    elif which == "dated":
        blob = seal.unpack(SOURCE / "retail-adapt.json.gz")
        if retail.training_receipt(blob) != json.loads(retail.LOCK.read_bytes()):
            raise ValueError("dated fit lock mismatch")
        for r in blob["records"]:
            previous[("dated", r["ordinal"], 0)] = [
                {k: s[k] for k in ("day", "policy")} for s in r["cases"]
            ]
    else:
        raise ValueError("unexpected data group")
    return previous


def examples(which, source, scoring):
    if which == "primary":
        seal.corpus(source, heldout=scoring)
        for h, extra, questions in inputs("score" if scoring else "adapt", source):
            for seed in SEEDS:
                yield (h.task, h.index, seed), h, extra, questions
    else:
        initial = retail_data.load(source)
        users = retail_data.cohort(initial)
        final = retail_data.load(source, set(users)) if scoring else None
        for i, user in enumerate(users):
            later = retail_data.future(final.get(user, {})) if scoring else None
            yield ("dated", i, 0), retail_data.prefix(initial[user]), (), later


def read(path, stamp, key):
    value = seal.unpack(path)
    if value["stamp"] != stamp or tuple(value["row"]["key"]) != key:
        raise ValueError("stale checkpoint")
    return value["row"]


def file(out, which, phase):
    return out / f"gate-{which}-{phase}.json.gz"


def load(out, which, phase, keys, parent=None):
    blob = seal.unpack(file(out, which, phase))
    if (
        blob["stamp"] != seal.digest([specification(), which, phase, parent])
        or [tuple(r["key"]) for r in blob["records"]] != list(keys)
        or blob["result"] != seal.digest(seal.stable(blob["records"]))
    ):
        raise ValueError("validation comparison changed")
    return blob


def run(which, phase, source, out, jobs):
    t, c = time.perf_counter(), time.process_time()
    archived = parents(which)
    scoring = phase == "score"
    parent, fitted = None, {}
    if scoring:
        model = load(out, which, "fit", archived)
        parent = model["result"]
        fitted = {tuple(r["key"]): r["cases"] for r in model["records"]}
    target = file(out, which, phase)
    if target.exists():
        print("Verified", load(out, which, phase, archived, parent)["result"])
        return
    spec = specification()
    stamp = seal.digest([spec, which, phase, parent])
    root = out / "checkpoints" / which / phase
    root.mkdir(parents=True, exist_ok=True)
    files, tasks = {}, {}
    ctx = multiprocessing.get_context("spawn")
    with concurrent.futures.ProcessPoolExecutor(max_workers=jobs, mp_context=ctx) as pool:
        for k, h, extra, late in examples(which, source, scoring):
            path = root / ("-".join(map(str, k)) + ".json.gz")
            files[k] = path
            if path.exists():
                read(path, stamp, k)
                continue
            future = pool.submit(job, path, stamp, k, h, archived[k], fitted.get(k), extra, late)
            tasks[future] = k
        if list(files) != list(archived):
            raise ValueError("cohort changed")
        for i, f in enumerate(concurrent.futures.as_completed(tasks), 1):
            if f.result() != tasks[f]:
                raise ValueError("job mismatch")
            if i % 25 == 0 or i == len(tasks):
                print(
                    which, phase, i, "of", len(tasks), round(time.perf_counter() - t), flush=True
                )
    if spec != specification():
        raise ValueError("comparison changed while running")
    rows = [read(path, stamp, k) for k, path in files.items()]
    result = seal.digest(seal.stable(rows))
    cost = dict(
        cpu=time.process_time() - c + sum(r["runtime"]["cpu"] for r in rows),
        wall=time.perf_counter() - t,
        workers=jobs,
        reused=len(files) - len(tasks),
        peak=max([peak()] + [r["runtime"]["peak"] for r in rows]),
    )
    seal.pack(dict(stamp=stamp, records=rows, cost=cost, result=result), target)
    print(
        "Verified",
        which,
        phase,
        load(out, which, phase, archived, parent)["result"],
        cost,
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("group", choices=SETS)
    p.add_argument("phase", choices=("fit", "score"))
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, default=Path("runs/gates"))
    p.add_argument("--jobs", type=int, default=2)
    a = p.parse_args()
    run(a.group, a.phase, a.source, a.out, a.jobs)
