"""Build all numerical summaries from integrity-checked records."""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from pathlib import Path

from . import seal
from .analysis import reports
from .check import ROOT, check
from .costs import resources


def generate(folder, out):
    check(folder)
    a, s, b, c = (
        seal.unpack(folder / f"{name}.json.gz")
        for name in ("adapt", "structure", "score", "reader")
    )
    out.mkdir(parents=True, exist_ok=True)
    reports(out, a, s, b, c)
    resources(out, a, s, b, c)


def load(folder, name):
    with (Path(folder) / (name + ".csv")).open(newline="", encoding="utf8") as f:
        return list(csv.DictReader(f))


def summary(folder=ROOT):
    files = [
        "controllers",
        "structure",
        "pending",
        "acquisition",
        "actions",
        "paired",
        "resources",
    ]
    return {
        k: dict(rows=len(load(folder, k)), sha=seal.sha((folder / (k + ".csv")).read_bytes()))
        for k in files
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=ROOT)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    folder = args.folder
    if args.check:
        with tempfile.TemporaryDirectory() as tmp:
            generated = Path(tmp)
            generate(folder, generated)
            if (
                summary(folder) != summary(generated)
                or (folder / "phases.json").read_bytes()
                != (generated / "phases.json").read_bytes()
            ):
                raise ValueError("regenerated table differs")
    else:
        generate(folder, folder)
    print(json.dumps(summary(folder), indent=2))


if __name__ == "__main__":
    main()
