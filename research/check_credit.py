"""Measure routing differences on exactly the same eight public training groups."""

import json
from collections import Counter

import numpy as np

from memhelix.policy import PLANS, Manager

from .contract import FIT, RUN, clock, elapsed
from .learn import G, Rewards, credit_module, prefixes, route
from .population import gallery
from .prepare import save, verify_tree


def check():
    start = clock()
    verify_tree(FIT)
    m = Manager.from_data(json.loads((RUN / "gallery/11/E0.json").read_text())["model"])
    upstream = credit_module(FIT)
    examples = prefixes(m, gallery(FIT, "train"))
    rng = np.random.default_rng(11001)
    counts = Counter()
    summary = []
    for i in rng.choice(len(examples), size=8, replace=False):
        prefix, session, x = examples[i]
        p = m.forward(x)[1]
        actions = (
            (rng.random((G, len(p), 1)) > p.cumsum(1)[None, :, :]).sum(2).clip(0, len(PLANS) - 1)
        )
        table = Rewards(prefix, session, m.recipe, True)
        counts.update(table.ops * G)
        r = table.run(actions)
        adv = (r - r.mean()) / (r.std() + 1e-6)
        deltas, calls = table.marginal(actions, r)
        a, b, c = [route(upstream, name, deltas, adv, table.ops) for name in ("E2", "E3", "E4")]
        summary.append(
            {
                "calls": calls,
                "max_e2_e3": float(abs(a - b).max()),
                "max_e3_e4": float(abs(c - b).max()),
                "conservation": max(float(abs(z.sum(1) - adv).max()) for z in (a, b, c)),
            }
        )
    return {
        "source": "gallery training episodes",
        "start": "E0",
        "seed": 11,
        "operations": dict(counts),
        "groups": summary,
        "cost": elapsed(start),
    }


if __name__ == "__main__":
    report = check()
    print(report)
    save("results/router-check.json", report)
