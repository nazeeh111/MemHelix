"""A separate, dated, per-account evaluation of the fixed manager."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import multiprocessing
import platform
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np

from memhelix.evolution.index import Index
from memhelix.evolution.repair import Ledger, Lesson
from memhelix.evolution.weights import supervised

from . import retail_data as data
from . import seal
from .adapt import finals, fresh
from .baselines import bm25
from .evaluate import METRICS, choose, deployment, metrics
from .instruments import meter, storage
from .run import peak
from .streams import as_digits, compare, complete, equal, shortcut, singleton

SPEC = Path("evidence/retail-freeze.json")
LOCK = Path("evidence/retail-training.json")
SCRIPTS = (
    "study/retail.py",
    "study/retail_data.py",
    "study/retail_report.py",
    "study/analysis.py",
    "docs/retail.md",
)
POLICIES = (
    "fresh",
    "cited",
    "tested",
    "retain",
    "supervised",
    "one_pass",
    "fixed_proposer",
    "fixed_harness",
    "first_round",
    "unvalidated",
)
METHODS = (*POLICIES, "bm25", "product_mode", "consistent", "unique_policy")


def specification():
    return {
        "primary": seal.verify(),
        "files": {name: seal.sha(Path(name).read_bytes()) for name in SCRIPTS},
        "workbook": data.BOOK_SHA,
    }


def contract(register=False):
    spec = specification()
    info = dict(spec=spec, digest=seal.digest(spec))
    if register:
        with SPEC.open("x") as f:
            f.write(json.dumps(info, indent=2, sort_keys=True) + "\n")
    if json.loads(SPEC.read_bytes()) != info:
        raise ValueError("chronological trial differs from its registration")
    return info["digest"]


def ledger(history):
    rule = supervised()
    log = Ledger(history.sources, rule, len(history.rounds))
    answers = {}
    for epoch, (fit, gate) in enumerate(history.rounds):
        for t in fit:
            log.add(Lesson(t.q, epoch, "fit", t.q.at + 1, t.label))
        for t in gate:
            prediction, source = log.index.observe(t.q).read(rule.initial)
            hit = prediction == t.label
            log.add(
                Lesson(
                    t.q,
                    epoch,
                    "gate",
                    t.q.at + 1,
                    prediction if hit else None,
                    None if hit else prediction,
                    (source,) if source is not None else (),
                )
            )
            answers[t.q.uid] = t.label
    return log, answers


def retirement(history, j):
    dates = sorted({s.at for s in history.sources})
    if len(dates) != len(history.rounds) or not 0 <= j < len(dates):
        raise ValueError("unexpected order day")
    return {s.uid for s in history.sources if s.at == dates[j]}


def adapt(history):
    clock = {}
    with meter(clock, "start"):
        log, labels = ledger(history)
        initial = finals(log.table.solve())
        old_path = complete(log.table, labels).solve()
        old = singleton(old_path)
    cases = []
    for day in range(len(history.rounds)):
        dead = retirement(history, day)
        clone = log.copy()
        with meter(clock, "repair"):
            work = clone.retract(dead)
            reach = clone.table.solve()
        with meter(clock, "fresh"):
            rebuilt = fresh(log, dead)
            reference = rebuilt.table.solve()
        if (
            reach != reference
            or not equal(clone.table, rebuilt.table)
            or clone.reverse != rebuilt.reverse
            or clone.lessons != rebuilt.lessons
            or clone.dependencies != rebuilt.dependencies
            or clone.index.sources != rebuilt.index.sources
            or clone.observations != rebuilt.observations
        ):
            raise ValueError("repaired training data differ from fresh training")
        with meter(clock, "full_controls"):
            truth = complete(rebuilt.table, labels)
            policy = singleton(truth.solve())
            if policy not in reach.final:
                raise ValueError("reference excluded")
            controls = compare(truth)
            for name in ("cited", "tested"):
                stale, _ = shortcut(log, rebuilt, old_path, dead, name)
                controls[name] = singleton(complete(stale, labels).solve())
        policies = dict(fresh=policy, retain=old, **controls)
        if set(policies) != set(POLICIES):
            raise ValueError("wrong controls")
        cases.append(
            {
                "day": day,
                "work": asdict(work),
                "policy": {k: as_digits(v) for k, v in policies.items()},
                "possible": finals(reach),
                "unknown": sum(v.known is None for v in clone.lessons.values()),
            }
        )
    return dict(
        before=initial,
        sources=len(history.sources),
        lessons=len(log.lessons),
        cases=cases,
        clock=clock,
        storage=storage(log),
    )


def default(index, q):
    """Use the item's modal quantity. Fall back to the customer's overall mode."""
    docs = [s for s in index.sources.values() if s.at < q.at]
    matches = [s for s in docs if s.text.split()[0] == q.text.split()[0]]
    choices = matches or docs
    votes = Counter(v.value for v in choices)
    return max(choices, key=lambda v: (votes[v.value], v.at, v.uid)).value if choices else ""


def check_sources(decision, live, question):
    """Each hypothetical nonempty action must be backed by literal, eligible evidence."""
    for option in decision["options"]:
        if bool(option["value"]) != bool(option["sources"]):
            raise ValueError("unbacked action")
        for uid in option["sources"]:
            v = live.sources.get(uid)
            if (
                v is None
                or v.value != option["value"]
                or v.scope != question.scope
                or v.at >= question.at
            ):
                raise ValueError("ineligible citation")


def score(history, held, frozen):
    book = {}
    if not held:
        return dict(n=0, days=0, cases=[], clock=book)
    if min(x.q.at for x in held) <= max(v.q.at + 1 for _, gate in history.rounds for v in gate):
        raise ValueError("overlapping order windows")
    with meter(book, "original"):
        old = Index(history.sources)
        before = deployment(old, frozen["before"], "first")
        base = [old.observe(t.q) for t in held]
    cases = []
    for stage in frozen["cases"]:
        dead = retirement(history, stage["day"])
        with meter(book, "load"):
            live = Index(s for s in history.sources if s.uid not in dead)
        with meter(book, "migrate"):
            deployed = deployment(live, stage["possible"], "first", before)
        with meter(book, "rebuild"):
            rebuilt = deployment(live, stage["possible"], "first")
        if (
            deployed.index.data != rebuilt.index.data
            or deployed.index.scopes != rebuilt.index.scopes
            or deployed.index.sources != rebuilt.index.sources
        ):
            raise ValueError("deployment mismatch")
        totals = {k: [0] * len(METRICS) for k in METHODS}
        available = {s.value for s in live.sources.values()}
        product = {(s.text.split()[0], s.value) for s in live.sources.values()}
        matched = {"certified_base": 0, "certified_kept": 0, "item_base": 0, "item_kept": 0}
        for t, prior in zip(held, base, strict=True):
            with meter(book, "serve"):
                decision = deployed.certify(t.q)
            with meter(book, "controls"):
                obs = live.observe(t.q)
                values = {k: choose(obs, [v]) for k, v in stage["policy"].items()}
                values["consistent"] = choose(obs, stage["possible"])
                values["unique_policy"] = (
                    values["consistent"] if len(stage["possible"]) == 1 else None
                )
                values["bm25"] = bm25(live, t.q, "first")
                values["product_mode"] = default(live, t.q)
                original = choose(prior, [stage["policy"]["retain"]])
                if decision["value"] != values["consistent"]:
                    raise ValueError("deployed and complete indexes gave different decisions")
                check_sources(decision, live, t.q)
                if choose(prior, frozen["before"]) == t.label and t.label in available:
                    matched["certified_base"] += 1
                    matched["certified_kept"] += int(values["consistent"] == t.label)
                    if (t.q.text.split()[0], t.label) in product:
                        matched["item_base"] += 1
                        matched["item_kept"] += int(values["consistent"] == t.label)
                if values["consistent"] is not None and values["consistent"] != values["fresh"]:
                    raise ValueError("invalid certificate")
                for name, v in values.items():
                    row = metrics(v, t.label, values["fresh"], original, available, False)
                    for i, entry in enumerate(row):
                        totals[name][i] += int(entry)
        cases.append(dict(day=stage["day"], scores=totals, matched=matched))
    return dict(n=len(held), days=len({t.q.at for t in held}), cases=cases, clock=book)


def job(path, stamp, ordinal, history, held=None, fitted=None):
    t, c = time.perf_counter(), time.process_time()
    result = adapt(history) if fitted is None else score(history, held, fitted)
    result["ordinal"] = ordinal
    result["runtime"] = dict(
        cpu=time.process_time() - c, wall=time.perf_counter() - t, peak=peak()
    )
    seal.pack(dict(stamp=stamp, result=result), path)
    return ordinal


def read(path, stamp, i):
    data = seal.unpack(path)
    if data["stamp"] != stamp or data["result"]["ordinal"] != i:
        raise ValueError("stale retail checkpoint")
    return data["result"]


def numeric(x):
    """Outside the field names, a public row contains only numbers and policies."""
    if isinstance(x, dict):
        for k, v in x.items():
            if not isinstance(k, str) or not k.isidentifier() or not k.isascii():
                raise ValueError("unexpected field")
            numeric(v)
    elif isinstance(x, list):
        for y in x:
            numeric(y)
    elif isinstance(x, str):
        if len(x) != 8 or set(x) - set("012345678"):
            raise ValueError("unexpected text in account-level diagnostics")
    elif not isinstance(x, (int, float)):
        raise ValueError("unexpected non-numeric payload")


def check_archive(blob, phase, parent=None):
    rows = blob["records"]
    if not rows or blob["phase"] != phase or blob["freeze"] != contract():
        raise ValueError("unexpected trial")
    if blob["parent"] != parent or blob["result"] != seal.digest(seal.stable(rows)):
        raise ValueError("unrecognized result")
    if [r["ordinal"] for r in rows] != list(range(len(rows))):
        raise ValueError("incomplete accounts")
    for r in rows:
        numeric(r)
        k = len(r["cases"])
        if [x["day"] for x in r["cases"]] != list(range(k)):
            raise ValueError("withdrawal order")
        if phase == "adapt":
            if (
                not 2 <= k <= data.ROUNDS
                or sum(x["work"]["removed"] for x in r["cases"]) != r["sources"]
            ):
                raise ValueError("incomplete withdrawal coverage")
            for x in r["cases"]:
                if x["policy"]["fresh"] not in x["possible"] or set(x["policy"]) != set(POLICIES):
                    raise ValueError("unreachable full-information policy")
        else:
            if (
                bool(r["n"]) != bool(k)
                or not r["days"] <= r["n"] <= r["days"] * data.QUERIES
                or r["days"] > data.DAYS
            ):
                raise ValueError("inconsistent scoring volume")
            for x in r["cases"]:
                if set(x["scores"]) != set(METHODS):
                    raise ValueError("missing comparator")
                for method, v in x["scores"].items():
                    z = dict(zip(METRICS, v, strict=True))
                    if (
                        z["n"] != r["n"]
                        or z["no_source"]
                        or z["n"] != z["definite"] + z["ambiguous"]
                    ):
                        raise ValueError("invalid task count")
                    if method in ("unique_policy", "consistent", "fresh") and z["wrong_replay"]:
                        raise ValueError("contradicted certification")
    return blob["result"]


def training_receipt(blob):
    key = check_archive(blob, "adapt")
    return dict(
        freeze=blob["freeze"],
        result=key,
        accounts=len(blob["records"]),
        withdrawals=sum(len(r["cases"]) for r in blob["records"]),
        lessons=sum(r["lessons"] for r in blob["records"]),
        sources=sum(r["sources"] for r in blob["records"]),
    )


def run(phase, path, out, jobs):
    began, cpu = time.perf_counter(), time.process_time()
    freeze = contract()
    parent, fitted = None, None
    if phase == "score":
        archive = seal.unpack(out / "retail-adapt.json.gz")
        receipt = training_receipt(archive)
        if receipt != json.loads(LOCK.read_bytes()):
            raise ValueError("the complete fitted archive must match the published lock")
        parent, fitted = receipt["result"], archive["records"]
    target = out / f"retail-{phase}.json.gz"
    if target.exists():
        print("Verified", check_archive(seal.unpack(target), phase, parent))
        return
    stamp = seal.digest([phase, freeze, parent])
    earlier = data.load(path)
    users = data.cohort(earlier)
    print("Eligible accounts", len(users), flush=True)
    if fitted is not None and len(fitted) != len(users):
        raise ValueError("missing training histories")
    later = data.load(path, set(users)) if fitted is not None else None
    folder = out / "checkpoints" / phase
    folder.mkdir(parents=True, exist_ok=True)
    paths = [folder / f"{i:05d}.json.gz" for i in range(len(users))]
    ctx = multiprocessing.get_context("spawn")
    pending, reused = {}, 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=jobs, mp_context=ctx) as pool:
        for i, user in enumerate(users):
            if paths[i].exists():
                read(paths[i], stamp, i)
                reused += 1
                continue
            future = pool.submit(
                job,
                paths[i],
                stamp,
                i,
                data.prefix(earlier[user]),
                data.future(later.get(user, {})) if later is not None else None,
                fitted[i] if fitted is not None else None,
            )
            pending[future] = i
        for done, f in enumerate(concurrent.futures.as_completed(pending), 1):
            if f.result() != pending[f]:
                raise ValueError("checkpoint key mismatch")
            if done % 20 == 0 or done == len(pending):
                print(
                    phase,
                    done + reused,
                    "of",
                    len(users),
                    int(time.perf_counter() - began),
                    "s",
                    flush=True,
                )
    rows = [read(p, stamp, i) for i, p in enumerate(paths)]
    data_blob = dict(
        phase=phase,
        freeze=freeze,
        parent=parent,
        records=rows,
        result=seal.digest(seal.stable(rows)),
    )
    data_blob["cost"] = dict(
        cpu=time.process_time() - cpu,
        wall=time.perf_counter() - began,
        peak=peak(),
        workers=jobs,
        reused=reused,
        numpy=np.__version__,
        python=platform.python_version(),
        platform=[platform.system(), platform.machine()],
    )
    print("Verified", check_archive(data_blob, phase, parent))
    seal.pack(data_blob, target)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("register", "adapt", "lock", "score"))
    p.add_argument("--book", type=Path, default=Path("runs/retail/retail.xlsx"))
    p.add_argument("--out", type=Path, default=Path("runs/retail"))
    p.add_argument("--jobs", type=int, default=3)
    a = p.parse_args()
    if a.phase == "register":
        print(contract(True))
    elif a.phase == "lock":
        receipt = training_receipt(seal.unpack(a.out / "retail-adapt.json.gz"))
        with LOCK.open("x") as f:
            f.write(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
        print(receipt)
    else:
        run(a.phase, a.book, a.out, a.jobs)


if __name__ == "__main__":
    main()
