"""Export auditable training decisions from the published receipt archive."""

import argparse
import json
from pathlib import Path

from memhelix.policy import MODEL_DIR, PATCHES
from .freeze import TRAINING, unpack, verify
from .prepare import save


FIELDS = (
    "old",
    "image",
    "short_plan",
    "low_overlap",
    "action",
    "false_recall",
    "retrieval",
    "abstained",
    "wrong_source",
    "extraction",
    "failure_rate",
    "abstention_rate",
    *("installed_" + p for p in PATCHES),
)


def trace(records, seed):
    data = records["service"][str(seed)]
    result = {
        "seed": seed,
        "starter": data["selected"]["E0"],
        "deployed": data["selected"]["recursive"],
        "trials": [],
    }
    for i in range(1, 5):
        r = data["log"][f"recursive-{i}"]
        info = r["info"]
        proposal = info["proposal"]
        if info["accepted"]:
            reason = "Promoted"
        elif not info["safe"]:
            reason = "Failed withdrawal check"
        elif info["dev"]["utility"] == info["prior"]["utility"]:
            reason = "Rejected on tie"
        else:
            reason = "Rejected on lower utility"
        result["trials"].append(
            {
                "round": i,
                "parent": r["parent"],
                "candidate": r["key"],
                "edit": info["patch"],
                "recipe": info["recipe"],
                "training_diagnosis": dict(zip(FIELDS, proposal["report"], strict=True)),
                "expectation": proposal["expectation"],
                "head_before_masking": proposal["probabilities"],
                "rl_updates": info["updates"],
                "rollouts": info["counts"]["rollouts"],
                "development_users": 8,
                "before": info["prior"],
                "after": info["dev"],
                "accepted": info["accepted"],
                "safe": info["safe"],
                "reason": reason,
            }
        )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--trial", type=int, choices=range(1, 5))
    parser.add_argument("--export", type=Path)
    parser.add_argument("--package", action="store_true")
    args = parser.parse_args()
    _, weights = verify()
    records = unpack(TRAINING)
    result = trace(records, args.seed)
    if args.package:
        if args.seed != 11 or args.trial or args.export:
            parser.error("package is bound to the complete seed 11 selection")
        save(MODEL_DIR / "decisions.json", result)
        return
    if args.trial:
        result = result["trials"][args.trial - 1]
    if args.export:
        key = result["candidate"] if args.trial else result["deployed"]
        if args.export.exists():
            raise FileExistsError(args.export)
        save(args.export, weights[key].dump())
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
