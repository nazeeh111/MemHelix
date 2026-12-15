"""Rerun the already selected deployment path using only the isolated fit data."""

from __future__ import annotations

import json
from pathlib import Path

from memhelix.policy import Manager, digest
from .contract import FIT, clock, elapsed
from .fit_service import train_reviser
from .learn import supervised, block
from .population import population
from .prepare import save, verify_tree


def replay():
    t = clock()
    verify_tree(FIT)
    spec = json.loads(Path("results/freeze.json").read_text())["spec"]
    if spec["fit"] != verify_tree(FIT):
        raise ValueError("wrong training data")
    expected = spec["selected"]["service"]["11"]
    train = population("training", 32)
    diag = population("diagnosis", 8)
    model, _ = supervised(Manager.random(11), FIT, 11)
    hashes = {"warm": digest(model.dump())}
    model, _ = block(model, train, FIT, 11000, steps=20)
    train_reviser(model, diag)
    hashes["E0"] = digest(model.dump())
    # Fixed by the published decision. No proposal, validation or selection occurs.
    model, _ = block(model.clone(model.recipe.with_patch("concepts")), train, FIT, 11001)
    train_reviser(model, diag)
    hashes["recursive"] = digest(model.dump())
    return {
        "path": hashes,
        "matched": {k: v == expected[k] for k, v in hashes.items()},
        "cost": elapsed(t),
        "seed": 11,
    }


if __name__ == "__main__":
    result = replay()
    print(result)
    save("runs/replay.json", result)
    if not all(result["matched"].values()):
        raise SystemExit("exact match failed")
