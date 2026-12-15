"""Manager/proposer co-adaptation, matched controls and memory architecture search."""

from __future__ import annotations

from dataclasses import asdict
from statistics import mean

import numpy as np

from memhelix.policy import PATCHES, Manager, Recipe, softmax
from .contract import FIT, RUN, SEEDS, Stages, accept, clock, elapsed, guard
from .learn import Adam, backward, block, supervised
from .metrics import evaluate, validation
from .population import population

# Bounded representation and retrieval edits. Reward edits are isolated in credit controls.
SEARCH = PATCHES[:4]
INACTIVE = PATCHES[4:]
CONTROLS = ("recursive", "fixed", "fixed_proposer", "once", "memrsi")
EXPECTATION = {
    "concepts": "Group equivalent terms when relevant evidence has little literal overlap.",
    "facets": "Expose media type, task state and source tails that a short pointer can lose.",
    "recency": "Move later matching observations ahead of older distractors.",
    "precision": "Discount lone matches and records with many unrelated keys.",
}


def train_reviser(m, examples):
    """Distill per-history counterfactual utility on training traces into the shared policy.

    The head can change throughout adaptation. A proposal at the next round is a single
    forward pass on a new diagnosis, with no access to development counterfactuals.
    """
    base = [evaluate(m, h, diagnosis=True) for h in examples]
    x = np.array([r["diagnosis"] for r in base])
    gain = np.full((len(x), len(PATCHES)), -5.0)
    evaluations = len(examples)
    for j, patch in enumerate(SEARCH):
        if getattr(m.recipe, patch):
            continue
        candidate = m.clone(m.recipe.with_patch(patch))
        for i, h in enumerate(examples):
            gain[i, j] = evaluate(candidate, h)["utility"] - base[i]["utility"]
            evaluations += 1
    if np.all(gain == -5.0):
        # Exhausted grammar. Train a neutral distribution, preserving matched head steps.
        gain[:, : len(SEARCH)] = 0
    target = softmax(25 * gain)
    opt = Adam(m, 0.025)
    for _ in range(8):
        hidden, p = m.forward(x, "revise")
        opt.step(backward(m, x, hidden, (p - target) / len(x), "revise", shared=False))
    return {
        "diagnostic_histories": evaluations,
        "head_updates": opt.t,
        "targets": target.mean(0).tolist(),
        "mean_diagnosis": x.mean(0).tolist(),
    }


def report_for(m, histories):
    rows = [evaluate(m, h, diagnosis=True) for h in histories]
    return np.mean([r["diagnosis"] for r in rows], axis=0).tolist()


def compare(parent, child, dev):
    before = validation(parent, dev)
    after = validation(child, dev)
    safe = guard(parent, child)
    return {
        "prior": before,
        "dev": after,
        "safe": safe,
        "accepted": accept("service", before, after, safe),
    }


def compatible(env, which, diagnosis, develop):
    """Training-free reconstructions. Both use the same source constraints and scorer."""
    initial = env.clone(rule="heuristic" if which == "memevolve" else "full")
    current, trace = initial, []
    population_ = [initial]
    for i, dev in enumerate(develop):
        pool = {}
        for m in population_:
            for p in SEARCH:
                if getattr(m.recipe, p):
                    continue
                candidate = m.clone(m.recipe.with_patch(p))
                key = tuple(asdict(candidate.recipe).values())
                if key in pool:
                    continue
                probe = [evaluate(candidate, h) for h in diagnosis]
                metric = mean(r["utility"] for r in probe)
                footprint = mean(r["index_bytes"] for r in probe)
                pool[key] = (metric, -footprint, candidate, p)
        if not pool:
            break
        order = sorted(pool.values(), key=lambda item: item[:2], reverse=True)
        if which == "memevolve":
            # Mutate both the best utility and a low-cost near-frontier variant.
            alt = [r for r in order if r[0] >= order[0][0] - 0.05]
            population_ = [order[0][2], max(alt, key=lambda r: r[1])[2]]
            chosen = order[0]
            critic = True
        else:
            # A second reader screens the patch on failure-discovery histories only.
            # This substitutes a fixed non-regression test for an LLM coding critic.
            prior = mean(evaluate(current, h, "quadratic")["utility"] for h in diagnosis)
            chosen = order[0]
            critic = (
                mean(evaluate(chosen[2], h, "quadratic")["utility"] for h in diagnosis) >= prior
            )
        result = compare(current, chosen[2], dev)
        result.update(
            round=i + 1,
            diagnostic_score=chosen[0],
            searched=len(pool),
            selected=asdict(chosen[2].recipe),
            critic=critic,
        )
        result["accepted"] = result["accepted"] and critic
        if result["accepted"]:
            current = chosen[2]
        if which == "reglos":
            population_ = [current]
        trace.append(result)
    return current, {"search": trace}


def fit_one(seed, fit=FIT, output=RUN):
    start = clock()
    run = Stages("service", seed, ["research/fit_service.py"], fit, output)
    train = population("training", 32)
    diagnostic = population("diagnosis", 8)
    dev = [population(f"development-{i}", 8) for i in range(4)]
    env, _ = run.stage("env", None, lambda: (Manager.random(seed), {}))
    warm, _ = run.stage("warm", env, lambda: supervised(env, fit, seed))

    def initial():
        model, info = block(warm, train, fit, seed * 1000, steps=20)
        info.update(train_reviser(model, diagnostic))
        return model, info

    e0, _ = run.stage("E0", warm, initial)
    models = {"env": env, "warm": warm, "E0": e0}
    for method in CONTROLS:
        current, attempted = e0, []
        # The once control gets a single initial proposal followed by all 40 updates.
        for i in range(4):
            parent = current

            def trial():
                patch = None
                proposal = {}
                m = parent.clone()
                if method in ("recursive", "fixed_proposer") or (method == "once" and i == 0):
                    report = report_for(parent, diagnostic)
                    proposer = e0 if method == "fixed_proposer" else parent
                    patch, distribution = proposer.propose(report, exclude=(*INACTIVE, *attempted))
                    proposal = {
                        "report": report,
                        "probabilities": distribution,
                        "expectation": EXPECTATION[patch],
                    }
                    m = parent.clone(parent.recipe.with_patch(patch))
                    if m.recipe == parent.recipe:
                        raise ValueError("inactive edit")
                stage = "E" + str(i + 1) if method == "memrsi" else "session"
                child, record = block(m, train, fit, seed * 1000 + i + 1, stage=stage)
                record.update(patch=patch, proposal=proposal, recipe=asdict(child.recipe))
                record.update(train_reviser(child, diagnostic))
                if method != "once" or i == 3:
                    record.update(compare(e0 if method == "once" else parent, child, dev[i]))
                return child, record

            candidate, log = run.stage(f"{method}-{i + 1}", parent, trial)
            if log["patch"]:
                attempted.append(log["patch"])
            if method == "once":
                current = candidate if i < 3 or log["accepted"] else e0
            elif log["accepted"]:
                current = candidate
        models[method] = current
    for name in ("memevolve", "reglos"):
        models[name], _ = run.stage(name, env, lambda: compatible(env, name, diagnostic, dev))
    for name in ("raw", "bm25", "heuristic"):
        models[name], _ = run.stage(name, env, lambda: (env.clone(rule=name), {}))
    # A strong static baseline including a full index and domain vocabulary.
    models["full_alias"], _ = run.stage(
        "full_alias", env, lambda: (env.clone(Recipe(concepts=True, facets=True), rule="full"), {})
    )
    run.finish(
        models,
        {
            "process": elapsed(start),
            "examples": len(train),
            "diagnostic": len(diagnostic),
            "dev": [len(d) for d in dev],
        },
    )
    return models


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--seeds", nargs="+", type=int, default=SEEDS)
    for chosen in p.parse_args().seeds:
        fit_one(chosen)
