"""Fit and freeze two small extractive answer models before any manager optimization."""

import time
from pathlib import Path

import numpy as np

from memhelix.media import checksum
from memhelix.policy import MODEL_DIR, expand, terms
from memhelix.reader import reader_features
from .population import gallery, population
from .prepare import save, verify_tree


def design(histories):
    x, y = [], []
    rng = np.random.default_rng(310)
    for h in histories:
        bank = [source for s in h.sessions for source in s.sources]
        now = bank[-1].at + 1
        lookup = [expand(terms(src.title + " " + src.text)) for src in bank]
        for q in h.later:
            words = expand(terms(q.question))
            positives = [
                i
                for i, src in enumerate(bank)
                if src.id in q.support or (src.image_id and src.image_id in q.support)
            ]
            negatives = sorted(
                (i for i in range(len(bank)) if i not in positives),
                key=lambda i: len(words & lookup[i]),
                reverse=True,
            )[:4]
            easy = [i for i in range(len(bank)) if i not in positives + negatives]
            negatives += rng.choice(easy, size=min(6, len(easy)), replace=False).tolist()
            for i in positives + negatives:
                x.append(reader_features(q.question, bank[i], now))
                y.append(float(i in positives))
    return np.array(x), np.array(y)


def logistic(x, y):
    # Penalized Newton steps. Balance the influence of rare cited evidence.
    prior = np.zeros(x.shape[1])
    prior[:10] = [-5, 1, 2, 0.3, 0.4, 1.4, -2, 4, 3, 2]
    w = np.zeros_like(prior)
    weights = np.where(y, 2.5, 1)

    def loss(beta):
        z = x @ beta
        return np.dot(weights, np.logaddexp(0, z) - y * z) + 9 * np.sum((beta - prior) ** 2)

    for _ in range(40):
        p = 1 / (1 + np.exp(-np.clip(x @ w, -40, 40)))
        jac = x.T @ (weights * (p - y)) + 18 * (w - prior)
        h = x.T @ (x * (weights * p * (1 - p))[:, None]) + np.eye(len(w)) * 18
        if np.linalg.norm(jac) < 1e-7:
            break
        step = np.linalg.solve(h, jac)
        before = loss(w)
        while loss(w - step) > before + 1e-10:
            step /= 2
        w -= step
    if np.linalg.norm(jac) > 1e-4 or not np.isfinite(w).all():
        raise ArithmeticError("reader did not converge")
    return w.tolist()


def fit(root=Path(".local/fit"), output=MODEL_DIR):
    start, cpu = time.perf_counter(), time.process_time()
    verify_tree(root)
    x, y = design(gallery(root, "train") + population("reader-initialization", 18))
    x2 = np.column_stack(
        [x, x[:, 2] * x[:, 4], x[:, 3] * x[:, 5], x[:, 2] ** 2, x[:, 9] ** 2, x[:, 8] * x[:, 9]]
    )
    specs = {
        "linear": dict(
            weights=logistic(x, y), threshold=-0.45, rank_weight=0.62, interactions=False
        ),
        "quadratic": dict(
            weights=logistic(x2, y), threshold=0.1, rank_weight=0.18, interactions=True
        ),
    }
    save(output / "readers.json", specs)
    return {
        "rows": len(x),
        "positive": int(y.sum()),
        "bytes": (output / "readers.json").stat().st_size,
        "sha256": checksum((output / "readers.json").read_bytes()),
        "wall_s": time.perf_counter() - start,
        "cpu_s": time.process_time() - cpu,
    }


if __name__ == "__main__":
    report = fit()
    print(report)
    save("results/readers.json", report)
