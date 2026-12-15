"""Pre-test sensitivity analysis. Extend the four-replay cap to every service write."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from unittest.mock import patch

import numpy as np

from memhelix.policy import PLANS, Manager, digest
from . import learn
from .contract import FIT, RUN, SEEDS, Stages, clock, elapsed
from .fit_service import compare, train_reviser
from .population import population


class FullReplay(learn.Rewards):
    """Change only the support mask. Retain the same initial states, questions and routers."""

    def __init__(self, prefix, session, recipe, public):
        super().__init__(prefix, session, recipe, public)
        if public or self.n > 5:
            raise ValueError("full replay control is for service sessions only")
        self.kinds = [s.kind for s in session.sources]

    def marginal(self, actions, base):
        partial, calls = super().marginal(actions, base)
        missing = [i for i, x in enumerate(partial[0]) if x is None]
        for j in missing:
            ablate = actions.copy()
            ablate[:, j] = len(PLANS)
            delta = base - self.run(ablate)
            for i, value in enumerate(delta):
                partial[i][j] = float(value)
            calls += len(actions)
        return partial, calls


def fit_one(seed, fit=FIT, output=RUN):
    start = clock()
    run = Stages(
        "service",
        seed,
        ["research/fit_service.py", "research/credit_control.py"],
        fit,
        output / "all_replay",
    )
    data = json.loads((output / "service" / str(seed) / "E0.json").read_text())
    if data.pop("checksum") != digest(data) or data["key"] != digest(data["model"]):
        raise ValueError("E0 checksum mismatch")
    e0 = Manager.from_data(data["model"])
    current = e0
    train = population("training", 32)
    diagnostic = population("diagnosis", 8)
    for i in range(4):
        dev = population(f"development-{i}", 8)

        def trial(parent=current, step=i, validation=dev):
            support, control = Counter(), Counter()

            class Measure(FullReplay):
                def marginal(self, actions, base):
                    support.update({k: len(base) for k in self.kinds})
                    # Each current source has one immediate supporting question.
                    # The pending negative adds no touch, so all counts tie.
                    touches = np.array([record[4][-self.n :] for record in self.queries]).sum(0)
                    if not np.all(touches == 1):
                        raise ValueError("unexpected support pattern")
                    control.update({k: len(base) for k in self.kinds[:4]})
                    return super().marginal(actions, base)

            # Scoped substitution runs the exact frozen optimizer without a second fork.
            with patch.object(learn, "Rewards", Measure):
                child, record = learn.block(
                    parent, train, fit, seed * 1000 + step + 1, stage=f"E{step + 1}"
                )
            record.update(train_reviser(child, diagnostic))
            record.update(compare(parent, child, validation))
            record.update(support=dict(support), four_support=dict(control))
            return child, record

        candidate, report = run.stage(f"all-{i + 1}", current, trial)
        if report["accepted"]:
            current = candidate
    run.finish({"memrsi_all": current}, {"process": elapsed(start), "start": data["key"]})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", nargs="+", type=int, default=SEEDS)
    for chosen in p.parse_args().seeds:
        fit_one(chosen)
