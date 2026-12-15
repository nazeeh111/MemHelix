"""Freeze once after all optimization. Materialize no final user until verification succeeds."""

from __future__ import annotations

import gzip
import json
import os
from pathlib import Path

from memhelix.policy import MODEL_DIR, Manager, digest

from .contract import RUN, SEEDS, check_readers, file_hashes
from .prepare import save

RESULTS = Path("results")
INDEX = RESULTS / "freeze.json"
WEIGHTS = RESULTS / "checkpoints.json.gz"
TRAINING = RESULTS / "training.json.gz"
SCORING = [
    "research/" + name + ".py"
    for name in ("freeze", "evaluate", "migration", "online", "heldout", "credit_control")
]
COUNT = {"service": 64, "shift": 48, "online": 48, "migration": 64, "gallery": 4, "locomo": 6}


def packed(obj):
    return gzip.compress(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(),
        compresslevel=9,
        mtime=0,
    )


def unpack(path):
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def collect(run=RUN):
    models, training, selected = {}, {}, {}
    code = set(SCORING) | {
        "memhelix/__init__.py",
        "memhelix/server.py",
        "research/__init__.py",
        "results/upstream.json",
        "results/readers.json",
        "docs/supplement.md",
    }
    fit_manifest = None
    for track in ("gallery", "service"):
        training[track], selected[track] = {}, {}
        for seed in SEEDS:
            root = run / track / str(seed)
            contract = json.loads((root / "contract.json").read_text())
            if (contract["track"], contract["seed"]) != (track, seed):
                raise ValueError("wrong checkpoint contract")
            if file_hashes(contract["files"]) != contract["files"]:
                raise ValueError("adaptation code drift")
            code.update(contract["files"])
            if fit_manifest and fit_manifest != contract["fit"]:
                raise ValueError("inconsistent fit corpus")
            fit_manifest = contract["fit"]
            complete = json.loads((root / "complete.json").read_text())
            local = set()
            for name, metadata in complete["log"].items():
                row = json.loads((root / f"{name}.json").read_text())
                check = row.pop("checksum")
                m = Manager.from_data(row["model"])
                if (
                    digest(row) != check
                    or row["binding"] != digest([contract, row["parent"], name])
                    or digest(m.dump()) != row["key"]
                    or metadata != {k: v for k, v in row.items() if k not in {"binding", "model"}}
                ):
                    raise ValueError("changed training record")
                models[row["key"]] = m.dump()
                local.add(row["key"])
            if not set(complete["selected"].values()) <= local:
                raise ValueError("missing selected checkpoint")
            if track == "service":
                for method in ("fixed", "recursive", "memrsi", "once", "fixed_proposer"):
                    records = [complete["log"][f"{method}-{i}"] for i in range(1, 5)]
                    if sum(r["info"]["updates"] for r in records) != 40:
                        raise ValueError("mismatched continuation budget")
                    retained = complete["selected"]["E0"]
                    for row in records:
                        if row["parent"] != retained:
                            raise ValueError("a rejected candidate became a parent")
                        info = row["info"]
                        if "accepted" in info:
                            if info["accepted"] != (
                                info["safe"] and info["dev"]["utility"] > info["prior"]["utility"]
                            ):
                                raise ValueError("invalid gate")
                            if method == "once" and not info["accepted"]:
                                retained = complete["selected"]["E0"]
                        if info.get("accepted", True):
                            retained = row["key"]
                    if retained != complete["selected"][method]:
                        raise ValueError("wrong service selection")
            else:
                retained = complete["selected"]["E0"]
                for i in range(1, 5):
                    row = complete["log"][f"trial_E{i}"]
                    info = row["info"]
                    if row["parent"] != retained or info["accepted"] != (
                        info["safe"] and info["dev"]["token_f1"] > info["prior"]["token_f1"]
                    ):
                        raise ValueError("invalid public trial")
                    if info["accepted"]:
                        retained = row["key"]
                if retained != complete["selected"]["promoted"]:
                    raise ValueError("wrong public selection")
            if track == "service":
                extra = run / "all_replay" / "service" / str(seed)
                other = json.loads((extra / "contract.json").read_text())
                if (
                    other["fit"] != fit_manifest
                    or file_hashes(other["files"]) != other["files"]
                    or (other["seed"], other["track"]) != (seed, track)
                ):
                    raise ValueError("sensitivity arm contract drift")
                extra_log = json.loads((extra / "complete.json").read_text())
                retained = complete["selected"]["E0"]
                if extra_log["extra"]["start"] != retained:
                    raise ValueError("extra run did not start at E0")
                for i in range(1, 5):
                    name = f"all-{i}"
                    row = json.loads((extra / (name + ".json")).read_text())
                    check = row.pop("checksum")
                    info = row["info"]
                    if (
                        digest(row) != check
                        or row["parent"] != retained
                        or row["binding"] != digest([other, retained, name])
                        or digest(row["model"]) != row["key"]
                        or info["updates"] != 10
                        or info["accepted"]
                        != (info["safe"] and info["dev"]["utility"] > info["prior"]["utility"])
                    ):
                        raise ValueError("invalid full replay checkpoint")
                    models[row["key"]] = Manager.from_data(row["model"]).dump()
                    complete["log"][name] = {
                        k: v for k, v in row.items() if k not in {"binding", "model"}
                    }
                    if info["accepted"]:
                        retained = row["key"]
                if retained != extra_log["selected"]["memrsi_all"]:
                    raise ValueError("full replay selection mismatch")
                complete["extra"]["additional_process"] = extra_log["extra"]["process"]
                complete["selected"]["memrsi_all"] = retained
            training[track][str(seed)] = complete
            selected[track][str(seed)] = complete["selected"]
    for slug, name in (("starter", "E0"), ("manager", "recursive")):
        if (
            digest(Manager.load(MODEL_DIR / f"{slug}.json").dump())
            != selected["service"]["11"][name]
        ):
            raise ValueError("package deviates from seed 11")
    return models, training, selected, code, fit_manifest


def freeze():
    if INDEX.exists():
        raise FileExistsError("freeze already exists, use verify")
    check_readers()
    models, training, selected, code, fit = collect()
    WEIGHTS.write_bytes(packed(models))
    TRAINING.write_bytes(packed(training))
    # Fresh namespace generated only after the complete selection has been validated.
    spec = {
        "version": 1,
        "seeds": list(SEEDS),
        "counts": COUNT,
        "selected": selected,
        "fit": fit,
        "files": file_hashes(
            code | {WEIGHTS, TRAINING, "memhelix/models/starter.json", "memhelix/models/manager.json"}
        ),
        "locomo_blob": "d95b872480b413d935821fdc3c84f8a8f5f29e73",
        "namespace": os.urandom(16).hex(),
    }
    save(INDEX, {"spec": spec, "digest": digest(spec)})
    return verify()[0]["digest"]


def verify():
    obj = json.loads(INDEX.read_text())
    spec = obj["spec"]
    if digest(spec) != obj["digest"] or spec["counts"] != COUNT or spec["seeds"] != list(SEEDS):
        raise ValueError("freeze corrupted")
    if file_hashes(spec["files"]) != spec["files"]:
        raise ValueError("frozen code, weights or receipts changed")
    raw = unpack(WEIGHTS)
    if any(digest(v) != k for k, v in raw.items()):
        raise ValueError("invalid checkpoint")
    models = {k: Manager.from_data(v) for k, v in raw.items()}
    return obj, models


def model_map(obj, models, track, seed):
    return {k: models[v] for k, v in obj["spec"]["selected"][track][str(seed)].items()}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["create", "verify", "compare"])
    args = parser.parse_args()
    if args.command == "create":
        print(freeze())
    elif args.command == "verify":
        print(verify()[0]["digest"])
    else:
        obj, _ = verify()
        weights, _, selected, _, _ = collect()
        if selected != obj["spec"]["selected"] or set(weights) != set(unpack(WEIGHTS)):
            raise ValueError("trained state differs from the published model hashes")
        print("All checkpoint hashes and selections reproduced.")
