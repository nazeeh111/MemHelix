"""Supervised projection and clipped state-conditioned GRPO. All gradients are explicit."""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from dataclasses import dataclass

import numpy as np

from memhelix.policy import Manager, PLANS, batch_features, projection
from memhelix.reader import extract, get_reader, query_terms, rank, reader_features, score_card
from .metrics import f1, normalize
from .population import episodes, gallery, teacher_map

G = 8
BATCH = 8
STEPS = 10
KL = 0.03
CLIP = 0.2


class Adam:
    def __init__(self, m, rate):
        self.m, self.rate, self.t = m, rate, 0
        self.first, self.second = {}, {}

    def step(self, gradients):
        self.t += 1
        norm = math.sqrt(sum(float((g * g).sum()) for g in gradients.values()))
        if not np.isfinite(norm):
            raise ArithmeticError("nonfinite gradient")
        for name, grad in gradients.items():
            g = grad / max(1.0, norm)
            a = self.first[name] = 0.9 * self.first.get(name, 0) + 0.1 * g
            b = self.second[name] = 0.999 * self.second.get(name, 0) + 0.001 * g * g
            self.m.weights[name] -= (
                self.rate * a / (1 - 0.9**self.t) / (np.sqrt(b / (1 - 0.999**self.t)) + 1e-8)
            )
        return norm


def backward(m, x, hidden, dz, head="write", shared=True):
    gradients = {head: hidden.T @ dz, head + "_b": dz.sum(0)}
    if shared:
        dh = (dz @ m.weights[head].T) * (1 - hidden**2)
        gradients.update(w=x.T @ dh, b=dh.sum(0))
    return gradients


def supervised(m, fit, seed):
    m = m.clone()
    labels = teacher_map(fit)
    speakers = {
        r["data_name"]: r["sample_id"]
        for r in map(json.loads, episodes(fit).read_text().splitlines())
    }
    x, y, batches = [], [], 0
    for h in gallery(fit, "train"):
        prefix = []
        for session in h.sessions:
            sid = session.sources[0].id.split(":")[0]
            targets = labels.get((speakers[h.user], sid))
            if targets is None:
                continue
            batches += 1
            x.extend(batch_features(session.sources, prefix))
            for s in session.sources:
                a = targets.get(s.id, 0)
                y.append(a)
                prefix.append(projection(s, PLANS[a], m.recipe))
    assert batches == 69
    x, y = np.array(x), np.array(y)
    rng = np.random.default_rng(seed)
    opt = Adam(m, 0.012)
    losses = []
    for _ in range(16):
        for idx in np.array_split(rng.permutation(len(x)), math.ceil(len(x) / 64)):
            hidden, p = m.forward(x[idx])
            dz = (p - np.eye(len(PLANS))[y[idx]]) / len(idx)
            opt.step(backward(m, x[idx], hidden, dz))
        losses.append(float(-np.log(m.forward(x)[1][np.arange(len(y)), y] + 1e-15).mean()))
    return m, {
        "rows": len(y),
        "sessions": batches,
        "counts": np.bincount(y, minlength=4).tolist(),
        "nll": losses,
        "updates": opt.t,
    }


def prefixes(m, histories):
    """Freeze one greedy bank trajectory per user for a block of updates."""
    data = []
    for h in histories:
        prefix = []
        for s in h.sessions:
            x = batch_features(s.sources, prefix)
            if s.probes:
                data.append((tuple(prefix), s, x))
            decisions = m.decisions(x)
            prefix += [projection(src, PLANS[a], m.recipe) for src, a in zip(s.sources, decisions)]
    return data


class Rewards:
    """Evaluate private session banks. Earlier items cannot change across rollouts.

    Only the highest LIMIT previous records can survive when adding new ones.
    Tabulation changes neither the frozen reader nor its tie order.
    """

    def __init__(self, prefix, session, recipe, public):
        self.n = len(session.sources)
        self.recipe = recipe
        self.queries = []
        self.sizes = []
        self.ops = ["UPDATE" if s.updated else "ADD" for s in session.sources]
        self.now = session.sources[0].at
        choices = [[projection(s, plan, recipe) for plan in PLANS] for s in session.sources]
        self.sizes = np.array([[len(card.keys) for card in plans] + [0] for plans in choices])
        reader = get_reader()
        self.reader = reader
        for q in session.probes:
            old = rank(q.question, prefix, recipe, self.now)
            keys = query_terms(q.question, recipe)
            matrix = np.array(
                [[score_card(keys, c, recipe, self.now) for c in plans] + [0] for plans in choices]
            )
            # Last index wins equal retrieval scores. Reverse old order for the same convention.
            sources = [c.source for c, _ in reversed(old)] + list(session.sources)
            previous = [score for _, score in reversed(old)]
            values, scores, cited = [], [], []
            for s in sources:
                logit = reader.score(reader_features(q.question, s, self.now), 0)
                answer = extract(q.question, s)
                supported = bool(s.id in q.support)
                value = (
                    f1(answer, q.gold)
                    if public
                    else float(supported and normalize(answer) == normalize(q.gold))
                )
                if recipe.contrast and not supported:
                    value -= 0.35
                values.append(value)
                scores.append(logit)
                cited.append(supported)
            self.queries.append((previous, matrix, values, scores, cited, float(q.gold is None)))

    def run(self, actions):
        """Each row of actions is a separate transaction. Index four means omit on replay."""
        n = len(actions)
        idx = np.arange(self.n)
        earned = np.zeros(n)
        for prev, table, values, scores, cited, decline in self.queries:
            matrix = table[idx, actions]
            if prev:
                matrix = np.column_stack([np.broadcast_to(prev, (n, len(prev))), matrix])
            order = (
                matrix.shape[1] - 1 - np.argsort(-matrix[:, ::-1], axis=1, kind="stable")[:, :3]
            )
            positive = np.take_along_axis(matrix, order, axis=1) > 0
            z = np.where(
                positive,
                np.array(scores)[order] - self.reader.rank_weight * np.arange(order.shape[1]),
                -np.inf,
            )
            i = z.argmax(axis=1)
            top = order[np.arange(n), i]
            reward = np.where(
                z.max(axis=1) < self.reader.threshold, decline, np.array(values)[top]
            )
            hit = np.any(np.array(cited)[order] & positive, axis=1)
            earned += reward + 0.12 * hit
        # A bounded key charge supplies feedback when answers tie.
        return earned / len(self.queries) - 0.012 * np.minimum(
            1, self.sizes[idx, actions] / 30
        ).mean(1)

    def marginal(self, actions, base):
        # Bound the number of replays. Select four current records with support first.
        touched = np.zeros(self.n)
        for _, _, _, _, cited, _ in self.queries:
            touched += np.asarray(cited[-self.n :], float)
        chosen = np.argsort(-touched, kind="stable")[:4]
        ablate = np.tile(actions, (len(chosen), 1))
        ablate[np.arange(len(ablate)), np.repeat(chosen, len(actions))] = len(PLANS)
        delta = base[:, None] - self.run(ablate).reshape(len(chosen), len(actions)).T
        out = [[None] * self.n for _ in base]
        for i, row in enumerate(out):
            for k, j in enumerate(chosen):
                row[j] = float(delta[i, k])
        return out, len(ablate)


def credit_module(fit):
    sys.path.insert(0, str((fit / "benchmark/train_memr1").resolve()))
    import loao_action_credit

    return loao_action_credit


def route(module, stage, marginals, advantages, operations):
    """Call the authors' exact standalone routers on reconstructed action spans."""
    ops = [operations] * len(advantages)
    if stage == "E1":
        result = module.group_center_loao_scores(marginals, ops)
    else:
        args = dict(
            marginal_scores=marginals,
            pair_rollout_indices=list(range(len(advantages))),
            rollout_group_advantages=advantages.tolist(),
        )
        if stage == "E2":
            result = module.route_final_state_anchored_loao(**args)
        elif stage in {"E3", "E4"}:
            result = module.route_adaptive_final_state_anchored_loao(
                **args, operations_by_pair=ops, support_confined_variance_control=stage == "E4"
            )
        else:
            raise ValueError("unknown credit rule")
    a = np.array([[0.0 if x is None else x for x in row] for row in result.action_advantages])
    if not np.isfinite(a).all() or any(
        a[i, j] != 0 for i, row in enumerate(marginals) for j, x in enumerate(row) if x is None
    ):
        raise ArithmeticError("bad credit support")
    if stage != "E1" and not np.allclose(a.sum(1), advantages, atol=1e-6):
        raise ArithmeticError("credit not conserved")
    return a


def loss_gradient(p, old, reference, actions, credit):
    """Gradient of negative clipped surrogate plus exact forward categorical KL."""
    rows = np.arange(len(p))[:, None]
    ratio = p[rows, actions] / np.maximum(old[rows, actions], 1e-15)
    enabled = np.where(credit >= 0, ratio <= 1 + CLIP, ratio >= 1 - CLIP)
    coefficient = np.where(enabled, -credit * ratio, 0.0)
    dz = np.zeros_like(p)
    np.add.at(dz, (np.broadcast_to(rows, actions.shape), actions), coefficient)
    dz -= p * coefficient.sum(axis=1, keepdims=True)
    logratio = np.log(np.maximum(p, 1e-15) / np.maximum(reference, 1e-15))
    kl = (p * logratio).sum(axis=1, keepdims=True)
    dz = dz / actions.shape[1] + KL * p * (logratio - kl)
    return dz / len(p), float(kl.mean()), float(1 - enabled.mean())


def block(parent, histories, fit, seed, *, stage="session", public=False, steps=STEPS, rate=0.005):
    """One block, eight samples per common state and two clipped epochs per minibatch."""
    if steps % 2:
        raise ValueError("use an even number of updates")
    rng = np.random.default_rng(seed)
    data = prefixes(parent, histories)
    if stage == "session" and parent.recipe.replay:
        stage = "E4"
    module = credit_module(fit) if stage != "session" else None
    model = parent.clone()
    opt = Adam(model, rate)
    counts = Counter()
    trace = []
    order = rng.choice(len(data), size=(steps // 2, BATCH), replace=len(data) < steps // 2 * BATCH)
    for ids in order:
        xx, aa, cc, rewards = [], [], [], []
        for i in ids:
            prefix, s, x = data[i]
            p = model.forward(x)[1]
            actions = (
                (rng.random((G, len(p), 1)) > p.cumsum(1)[None, :, :])
                .sum(2)
                .clip(0, len(PLANS) - 1)
            )
            env = Rewards(prefix, s, model.recipe, public)
            reward = env.run(actions)
            advantage = (reward - reward.mean()) / (reward.std() + 1e-6)
            counts["groups"] += 1
            counts["add_actions"] += env.ops.count("ADD") * G
            counts["update_actions"] += env.ops.count("UPDATE") * G
            counts["active"] += int(reward.std() > 1e-6)
            counts["rollouts"] += G
            counts["reward_questions"] += len(s.probes) * G
            if stage == "session":
                credit = np.repeat(advantage[:, None], len(p), axis=1) / len(p)
            else:
                marginals, calls = env.marginal(actions, reward)
                counts["replays"] += calls
                counts["replay_questions"] += calls * len(s.probes)
                credit = route(module, stage, marginals, advantage, env.ops)
            counts["nonzero_credit"] += int(np.count_nonzero(credit))
            xx.extend(x)
            aa.extend(actions.T)
            cc.extend(credit.T)
            rewards.extend(reward)
        x, actions, credit = np.asarray(xx), np.asarray(aa), np.asarray(cc)
        old, ref = model.forward(x)[1], parent.forward(x)[1]
        for _ in range(2):
            hidden, p = model.forward(x)
            dz, kl, clipped = loss_gradient(p, old, ref, actions, credit)
            grad = opt.step(backward(model, x, hidden, dz))
            trace.append(
                {"reward": float(np.mean(rewards)), "kl": kl, "clipped": clipped, "grad": grad}
            )
    if counts["nonzero_credit"] == 0:
        raise ArithmeticError("inactive training block")
    Manager.from_data(model.dump())
    return model, {"stage": stage, "updates": opt.t, "counts": dict(counts), "trace": trace}
