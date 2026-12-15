"""Inspect the pre-deployment gate and lineage without the training corpus."""

import json

from .policy import MODEL_DIR, Manager, digest


def decisions():
    record = json.loads((MODEL_DIR / "decisions.json").read_text())
    parent = digest(Manager.load(MODEL_DIR / "starter.json").dump())
    deployed = digest(Manager.load().dump())
    if (record["starter"], record["deployed"]) != (parent, deployed):
        raise ValueError("packaged decisions do not match the installed models")
    for row in record["trials"]:
        if row["parent"] != parent:
            raise ValueError("training decision has a rejected or unknown parent")
        passed = row["safe"] and row["after"]["utility"] > row["before"]["utility"]
        if passed != row["accepted"]:
            raise ValueError("published decision contradicts the promotion rule")
        if passed:
            parent = row["candidate"]
    if parent != deployed:
        raise ValueError("training lineage does not end at the packaged model")
    return record


def describe(record):
    lines = [
        "Development decisions for seed " + str(record["seed"]),
        "Round  Edit        Prior    Trial    Decision",
    ]
    for r in record["trials"]:
        lines.append(
            f"{r['round']:>5}  {r['edit']:<9}  {r['before']['utility']:>6.2%}   "
            f"{r['after']['utility']:>6.2%}   {r['reason']}"
        )
    return "\n".join(lines)
