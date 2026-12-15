"""Compatible alternatives with extra interaction features and a corpus-wide retriever."""

from collections import Counter
from math import log

import numpy as np

from memhelix.evolution.index import STATES, A, K, read_list
from memhelix.policy import terms


def design(v):
    return (
        [int(v.state == s) for s in range(STATES)]
        + [int(bool(x)) for x in v.choices]
        + [int(v.choices[i] == v.choices[j]) for i in range(A) for j in range(i)]
    )


def ridge_fit(stats):
    """Predict residual returns from all pairwise agreements. Share the same fit and gate data."""
    rows = sorted(stats.rows.values(), key=lambda v: v.uid)
    train = [v for v in rows if v.split == "fit"]
    x = np.asarray([design(v) for v in train], dtype=np.float64)
    prior = np.asarray(stats.rule.prior) / 8
    y = np.array([[float(s == v.known) for s in v.choices] for v in train])
    residual = y - prior[[v.state for v in train]]
    beta = np.linalg.solve(x.T @ x + 4 * np.eye(x.shape[1]), x.T @ residual)
    weights = np.rint(beta * 100000).astype(np.int64).tolist()
    old = stats.rule.initial
    gain = sum(
        v.difference(old[v.state], ridge_pick(v, stats.rule, weights))[0]
        for v in rows
        if v.split == "gate"
    )
    return {"weights": weights, "gain": gain}


def ridge_pick(v, rule, weights):
    if weights is None:
        return rule.initial[v.state]
    scores = np.asarray(design(v), dtype=np.int64) @ weights
    return int(np.argmax(scores + np.asarray(rule.prior[v.state]) * 12500))


def bm25(index, q, reader):
    """Recompute document frequencies and average length on eligible history only."""
    docs = [
        (e, Counter(terms(e.text))) for e in index.scopes.get(q.scope, {}).values() if e.at < q.at
    ]
    if not docs:
        return ""
    query = set(terms(q.text))
    n = len(docs)
    mean = max(1, sum(sum(c.values()) for _, c in docs) / n)
    df = Counter(word for _, doc in docs for word in doc if word in query)
    ranked = []
    for e, doc in docs:
        factor = 1.2 * (0.25 + 0.75 * sum(doc.values()) / mean)
        score = sum(
            log(1 + (n - df[t] + 0.5) / (df[t] + 0.5)) * 2.2 * doc[t] / (doc[t] + factor)
            for t in sorted(query)
            if doc[t]
        )
        if score > 0 or q.scope:
            ranked.append((score, e.at, e.uid))
    top = [k for _, _, k in sorted(ranked, reverse=True)[:K]]
    return read_list(top, index.sources, reader)[0]
