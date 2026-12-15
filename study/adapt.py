"""Adapt using training partitions only. Returns structural and numeric receipts."""

from __future__ import annotations

from dataclasses import asdict, replace

from memhelix.evolution.audit import next_audit, outcomes, plan, priorities
from memhelix.evolution.coupling import Dependence
from memhelix.evolution.index import A, Index
from memhelix.evolution.repair import Ledger
from memhelix.evolution.weights import supervised

from .baselines import ridge_fit
from .data import EPOCHS, randomizer
from .instruments import meter, storage
from .streams import (
    as_digits,
    compare,
    complete,
    equal,
    logging,
    shortcut,
    singleton,
    withdrawals,
)

BUDGET = 4
METHODS = (
    "uniform",
    "disagreement",
    "recent",
    "new",
    "margin",
    "terminal",
    "one_step",
    "essential",
)
TARGETED = ("untargeted", "disagreement", "terminal", "essential", "minimax")


def finals(reach):
    return [as_digits(p) for p in reach.final]


def request(stats, uid, labels):
    row = stats.rows[uid]
    if row.split != "gate" or row.known is not None:
        raise ValueError("only unknown gate labels may be requested")
    y = labels[uid]
    if y == row.excluded:
        raise ValueError("inconsistent reply")
    stats.replace(replace(row, known=y, excluded=None))


def acquire(stats, labels, seed, method, former):
    """A method can request judgments. It cannot see their values before choosing."""
    local = stats.copy()
    tie = {k: randomizer("tie", *seed, k).random() for k in sorted(local.rows)}
    record = []
    for i in range(BUDGET + 1):
        reach = local.solve()
        row = {"p": finals(reach)}
        record.append(row)
        if len(reach.final) == 1 or i == BUDGET:
            break
        if method == "new":
            options = priorities(local, reach, "disagreement")
            chosen = min(options, key=lambda k: (k in former, tie[k], k))
        else:
            chosen = next_audit(local, reach, method=method, tie=tie)
        row["ask"] = chosen
        request(local, chosen, labels)
    return record


def pending(log, h, labels, reach, seed):
    sources = list(log.index.sources.values())
    if h.task in ("sgd", "studio"):
        scopes = {t.q.scope for t in h.pending}
        sources.extend(s for s in h.sources if s.scope in scopes)
    index = Index(sources)
    views = [index.observe(t.q) for t in h.pending]
    different = [v for v in views if len(reach.actions(v.state, v.choices)) > 1]
    result = {"ambiguous": len(different)}
    if not different:
        return result
    target = (different[0],)
    dependency = Dependence(log.table, reach, target)
    result["fixed"] = len(dependency.fixed)
    result["pivotal"] = len(dependency.pivotal)
    result["comparisons"] = len(priorities(log.table, reach, "disagreement", target))
    result["pairs"] = dependency.pairs
    # Compatible completions must agree on every label except the influential one.
    pair = dependency.witness(min(dependency.fixed))
    if sum(y != pair[1][1][k] for k, y in pair[0][1].items()) != 1:
        raise ValueError("worlds differ in multiple judgments")
    for policy, world in pair:
        if singleton(complete(log.table, world).solve()) != policy:
            raise ValueError("unrealizable counterexample")
    tie = {k: randomizer("tie", *seed, k).random() for k in sorted(log.table.rows)}
    for method in TARGETED:
        scratch = log.table.copy()
        current = reach
        asks = []
        exact = True
        while len(outcomes(current, target)) > 1:
            if method == "minimax":
                p = plan(scratch, target=target, tie=tie, max_nodes=192, max_rows=6)
                if not asks:
                    result["initial"] = asdict(p)
                exact = exact and p.exact
                uid = p.ask
            elif method == "untargeted":
                uid = next_audit(scratch, current, tie=tie)
            else:
                uid = next_audit(scratch, current, tie=tie, method=method, target=target)
            request(scratch, uid, labels)
            asks.append(uid)
            current = scratch.solve()
        result[method] = asks
        if method == "minimax":
            result["exact_whole_path"] = exact
            if len(asks) > result["initial"]["worst"]:
                raise ValueError("violated planning bound")
    return result


def fresh(log, dead):
    if any(e.parents for e in log.index.sources.values()):
        raise ValueError("benchmark replay expects flat input sources")
    new = Ledger(
        (v for k, v in log.index.sources.items() if k not in dead),
        log.table.rule,
        len(log.table.counts),
        log.reader,
    )
    for v in log.lessons.values():
        if not dead.intersection(v.parents):
            new.add(v)
    return new


def interventions(log, dead, book, order):
    """Separate measured replay from verification, including a general query cache."""
    receipts = {}
    artifacts = {}
    for strategy in order:
        if strategy == "fresh":
            with meter(book, strategy):
                new = fresh(log, dead)
                reach = new.table.solve()
            work = dict(
                removed=len(dead),
                direct_lessons=len(log.lessons) - len(new.lessons),
                refreshed_rows=len(new.lessons),
                lists=len(new.lessons) * A,
            )
        else:
            new = log.copy()
            with meter(book, strategy):
                work = asdict(new.retract(dead, mode=strategy))
                reach = new.table.solve()
        receipts[strategy] = work
        artifacts[strategy] = (new, reach)
    rebuilt, known = artifacts["fresh"]
    for name, (new, reach) in artifacts.items():
        if not (
            new.lessons == rebuilt.lessons
            and new.index.sources == rebuilt.index.sources
            and new.observations == rebuilt.observations
            and new.reverse == rebuilt.reverse
            and new.dependencies == rebuilt.dependencies
            and equal(new.table, rebuilt.table)
            and reach == known
        ):
            raise ValueError(f"bad rebuild for {name}")
    return *artifacts["lists"], receipts


def repairing(h, log, labels, before, old_path, former, seed, case, dead):
    book = {}
    key = h.task, h.index, seed, case
    order = ["fresh", "query", "lists", "suffix"]
    randomizer("runtime", *key).shuffle(order)
    new, reach, work = interventions(log, dead, book, order)
    unknown = [k for k, v in new.table.rows.items() if v.known is None]
    with meter(book, "coupled"):
        proof = Dependence(new.table, reach)
        naive = priorities(new.table, reach, "disagreement")
        any_diff = sum(
            any(
                v.choices[e.parent[v.state]] != v.choices[e.proposal[v.state]]
                for e in reach.layers[v.epoch]
            )
            for v in new.table.rows.values()
            if v.known is None
        )

        dependence = dict(
            fixed=len(proof.fixed),
            pivotal=len(proof.pivotal),
            pairs=proof.pairs,
            cells=proof.cells,
            comparisons=len(naive),
            all_disagree=any_diff,
        )

    with meter(book, "partial"):
        partial = new.table.copy()
        for k in unknown:
            if randomizer("reveal", h.task, h.index, seed, k).random() < 0.25:
                request(partial, k, labels)
        quarter = partial.solve()
    controls = {}
    for method in METHODS:
        with meter(book, "acquire_" + method):
            controls[method] = acquire(new.table, labels, key, method, former)
    with meter(book, "pending"):
        questions = pending(new, h, labels, reach, key)
    with meter(book, "full_feedback"):
        truth = complete(new.table, labels)
        reference = truth.solve()
        selected = singleton(reference)
        decisions = compare(truth)
    with meter(book, "ridge"):
        ridge = ridge_fit(truth)
    # Evaluate only after every acquisition method has returned.
    if selected not in reach.final or selected not in quarter.final:
        raise ValueError("excluded the true policy")
    for receipt in controls.values():
        last = set(finals(reach))
        for step in receipt:
            if not set(step["p"]) <= last or as_digits(selected) not in step["p"]:
                raise ValueError("inconsistent policy certificate")
            last = set(step["p"])
    decisions.update(
        {
            "fresh": selected,
            "retain": singleton(old_path),
            "optimistic": singleton(new.table.solve(strategy="optimistic")),
            "cautious": singleton(new.table.solve(strategy="cautious")),
        }
    )
    shortcuts = {}
    for method in ("direct", "cited", "tested"):
        with meter(book, "shortcut_" + method):
            stale, size = shortcut(log, new, old_path, dead, method)
            full = complete(stale, labels)
            path = full.solve()
            limited = stale.solve()
        decisions[method] = singleton(path)
        shortcuts[method] = dict(
            refreshed=size,
            wrong_table=not equal(truth, full),
            wrong_path=reference != path,
            wrong_set=reach.final != limited.final,
            excludes=selected not in limited.final,
            possible=finals(limited),
        )
    uncertain = sum(e.result == "unknown" for layer in reach.layers for e in layer)
    return dict(
        removed=sorted(dead),
        work=work,
        clock=book,
        dependence=dependence,
        ridge=ridge,
        policy={k: as_digits(p) for k, p in decisions.items()},
        truth_path=[as_digits(singleton(truth.solve(t))) for t in range(EPOCHS + 1)],
        possible=finals(reach),
        quarter=finals(quarter),
        unknown=len(unknown),
        revealed=len(unknown) - sum(v.known is None for v in partial.rows.values()),
        ambiguity=uncertain,
        nodes=sum(map(len, reach.layers)),
        gate_n=truth.counts[:, 1].tolist(),
        promoted=sum(e.result == "promote" for layer in reference.layers for e in layer),
        trajectory=controls,
        pending=questions,
        shortcut=shortcuts,
        before=finals(before),
        former=len(former),
    )


def adapt(h, seed, *, measure=True):
    times = {}
    rule = supervised()
    with meter(times, "log"):
        log, labels = logging(h, seed, rule)
    with meter(times, "train"):
        before = log.table.solve()
        former = priorities(log.table, before, "disagreement")
    deletions = withdrawals(log, h.task, h.index, seed)
    old_path = complete(log.table, labels).solve()
    sizes = storage(log) if measure else {}
    trials = {}
    for case, removed in deletions.items():
        trials[case] = repairing(
            h, log, labels, before, old_path, former, seed, case, set(removed)
        )
    return dict(
        task=h.task,
        history=h.index,
        seed=seed,
        clock=times,
        storage=sizes,
        source_count=len(log.index.sources),
        conflict=sum(int(v.conflict) for v in h.learning),
        scenarios=trials,
    )
