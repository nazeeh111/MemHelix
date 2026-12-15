"""Public-episode reconstruction. No final examples are loaded by this executable."""

from .contract import FIT, RUN, SEEDS, Stages, accept, clock, elapsed, guard
from .learn import block, supervised
from .metrics import validation
from .population import gallery
from memhelix.policy import Manager


def fit_one(seed, fit=FIT, output=RUN):
    start = clock()
    run = Stages("gallery", seed, ["research/fit_gallery.py"], fit, output)
    train, dev = gallery(fit, "train"), gallery(fit, "dev")
    if len(train) != 8 or len(dev) != 3:
        raise ValueError("unexpected fit partition")
    env, _ = run.stage("env", None, lambda: (Manager.random(seed), {}))
    warm, _ = run.stage("warm", env, lambda: supervised(env, fit, seed))

    def optimize(parent, mode, i, count, gate=False):
        child, report = block(
            parent, train, fit, seed * 1000 + i, stage=mode, public=True, steps=count
        )
        if gate:
            old = validation(parent, dev, True)
            score = validation(child, dev, True)
            safe = guard(parent, child)
            report.update(
                dev=score, prior=old, safe=safe, accepted=accept("gallery", old, score, safe)
            )
        return child, report

    e0, _ = run.stage("E0", warm, lambda: optimize(warm, "session", 0, 20))
    models = {"env": env, "warm": warm, "E0": e0}
    retained, trajectory, fixed, direct = e0, e0, e0, warm
    # Run the published order both as a diagnostic sequence and with an independent gate.
    for i, mode in enumerate(("E1", "E2", "E3", "E4"), 1):
        same = trajectory.dump() == retained.dump()
        candidate, report = run.stage(
            "trial_" + mode, retained, lambda: optimize(retained, mode, i, 10, True)
        )
        if report["accepted"]:
            retained = candidate
        if same:
            trajectory = candidate
        else:
            trajectory, _ = run.stage(
                "path_" + mode, trajectory, lambda: optimize(trajectory, mode, i, 10)
            )
        models[mode] = trajectory
        fixed, _ = run.stage(f"fixed{i}", fixed, lambda: optimize(fixed, "session", i, 10))
    for i in range(5):
        direct, _ = run.stage(
            f"direct{i}", direct, lambda: optimize(direct, "E4", i, 20 if i == 0 else 10)
        )
    models.update(
        promoted=retained,
        fixed=fixed,
        direct=direct,
        raw=env.clone(rule="raw"),
        bm25=env.clone(rule="bm25"),
    )
    for name in ("raw", "bm25"):
        run.stage(name, env, lambda: (models[name], {}))
    run.finish(
        models,
        {
            "process": elapsed(start),
            "train_histories": len(train),
            "dev_histories": len(dev),
            "train_q": sum(len(h.later) for h in train),
        },
    )
    return models


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--seeds", nargs="+", type=int, default=SEEDS)
    for chosen in p.parse_args().seeds:
        fit_one(chosen)
