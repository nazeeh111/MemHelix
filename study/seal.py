"""Content hashes for the protocol, implementation, data versions and stage receipts."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import subprocess
from pathlib import Path

from .choice import ENGINE, MODEL, SAMPLE
from .data import REPOS, SEEDS, TEST, N

FREEZE = Path("evidence/freeze.json")
STUDY = (
    "__init__.py",
    "prior.py",
    "data.py",
    "studio.py",
    "streams.py",
    "instruments.py",
    "adapt.py",
    "baselines.py",
    "evaluate.py",
    "choice.cpp",
    "choice.py",
    "seal.py",
    "run.py",
)
EMBED = (
    "memhelix/policy.py",
    "memhelix/media.py",
    "memhelix/fixtures.py",
    "memhelix/evolution/prior.json",
    "docs/study.md",
    "docs/replay.md",
)


def raw(obj):
    return json.dumps(
        obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def digest(obj):
    return sha(raw(obj))


def contract():
    names = [
        *(Path("study") / name for name in STUDY),
        *map(Path, EMBED),
        *sorted(Path("memhelix/evolution").glob("*.py")),
    ]
    return {
        "version": 2,
        "files": {p.as_posix(): sha(p.read_bytes()) for p in names},
        "corpora": {k: list(v) for k, v in REPOS.items()},
        "engine": ENGINE,
        "model": MODEL,
        "tasks": N,
        "seeds": list(SEEDS),
        "queries": TEST,
        "model_queries": SAMPLE,
    }


def register():
    spec = contract()
    with FREEZE.open("x", encoding="utf8") as f:
        json.dump({"spec": spec, "digest": digest(spec)}, f, indent=2, sort_keys=True)
        f.write("\n")
    return digest(spec)


def verify():
    root = json.loads(FREEZE.read_bytes())
    current = contract()
    if digest(root["spec"]) != root["digest"] or root["spec"] != current:
        failed = {k for k, v in root["spec"]["files"].items() if current["files"].get(k) != v}
        raise ValueError(f"protocol diverged, check files {sorted(failed)}")
    return root["digest"]


def corpus(root, heldout=False):
    """Check the actual public sources at the pinned commits. Ignore unrelated files."""
    selection = {
        "clinc": ["data/data_full.json"],
        "tasks": ["banking_data/train.csv"],
        "sgd": ["train"],
    }
    if heldout:
        selection["tasks"].append("banking_data/test.csv")
        selection["sgd"].append("test")
    for key, (_, commit) in REPOS.items():
        cmd = ["git", "-C", str(Path(root) / key)]
        if subprocess.check_output(cmd + ["rev-parse", "HEAD"], text=True).strip() != commit:
            raise ValueError(f"unexpected {key} revision")
        subprocess.run(cmd + ["diff", "--quiet", "HEAD", "--", *selection[key]], check=True)
        unexpected = subprocess.check_output(cmd + ["ls-files", "--others", "--", *selection[key]])
        if any(name.endswith((b".csv", b".json")) for name in unexpected.splitlines()):
            raise ValueError(f"unexpected {key} input")


def pack(obj, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.part")
    payload = raw(obj)
    with temp.open("wb") as out:
        with gzip.GzipFile(
            fileobj=out, mode="wb", filename="", mtime=0, compresslevel=6
        ) as compressed:
            compressed.write(
                b'{"sha256":"' + sha(payload).encode() + b'","data":' + payload + b"}"
            )
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)


def unpack(path):
    obj = json.loads(gzip.decompress(Path(path).read_bytes()))
    if digest(obj["data"]) != obj["sha256"]:
        raise ValueError("incorrect archive checksum")
    return obj["data"]


def stable(x):
    if isinstance(x, dict):
        return {
            k: stable(v) for k, v in x.items() if k not in {"clock", "storage", "runtime", "cost"}
        }
    if isinstance(x, (list, tuple)):
        return [stable(v) for v in x]
    return x


def logical_result(phase, records):
    if phase == "reader":
        records = [
            {**r, "records": [{**v, "calls": [c[:2] for c in v["calls"]]} for v in r["records"]]}
            for r in records
        ]
    return digest(stable(records))


def keys(phase):
    return [
        (task, h, seed)
        for task, n in N.items()
        for h in range(n)
        for seed in (SEEDS[:1] if phase == "reader" else SEEDS)
    ]


def key(row):
    return row["task"], row["history"], row["seed"]


def validate(obj, phase, freeze, parent=None):
    if (
        obj["phase"] != phase
        or obj["freeze"] != freeze
        or obj["parent"] != parent
        or list(map(key, obj["records"])) != keys(phase)
        or obj["result"] != logical_result(phase, obj["records"])
    ):
        raise ValueError(f"invalid or incomplete {phase} archive")
    return obj["result"]
