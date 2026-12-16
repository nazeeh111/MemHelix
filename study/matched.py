"""Post-study paired reader check at identical items, ordering, rankings and routing states.

Only the deterministic response is recomputed. Match it against the originally
recorded constrained reader on its prespecified subset. No fitting or model calls.
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np

from memhelix.evolution.index import Index

from . import seal
from .analysis import Bootstrap, interval, write_csv
from .choice import SAMPLE
from .data import SEEDS, TEST, N, histories
from .evaluate import METRICS, choose, context, unseen
from .run import peak

SETTINGS = ("supervised", "fresh", "consistent")
ARCHIVE = "reader-pairs.json.gz"
REPORT = "reader-pairs.csv"


def verified(folder, phase):
    meta = json.loads((folder / "verification.json").read_bytes())
    path = folder / f"{phase}.json.gz"
    expected = meta["artifacts"][phase]
    if seal.sha(path.read_bytes()) != expected["file"]:
        raise ValueError("wrong previously scored file")
    data = seal.unpack(path)
    if data["result"] != expected["logical"] or data["freeze"] != seal.verify():
        raise ValueError("mismatched experiment")
    return data


def reference(folder):
    data = verified(folder, "reader")
    if [seal.key(x) for x in data["records"]] != seal.keys("reader"):
        raise ValueError("reader history mismatch")
    rows = []
    for r in data["records"]:
        regular = [v for v in r["records"] if not v["extra"]]
        if [x["ordinal"] for x in regular] != list(range(SAMPLE)):
            raise ValueError("incorrect reader sample")
        rows.append(
            [[v["scores"][m][METRICS.index("correct")] for m in SETTINGS] for v in regular]
        )
    return rows


def run(root, folder, out):
    c, t = time.process_time(), time.perf_counter()
    seal.corpus(root, heldout=True)
    lock = json.loads((folder / "verification.json").read_bytes())
    stamp = seal.digest([lock, seal.sha(Path(__file__).read_bytes())])
    scores = {}
    for phase in ("adapt", "score"):
        source = verified(folder, phase)
        for r in source["records"]:
            if r["seed"] == SEEDS[0]:
                trial = r["scenarios"]["random"]
                k = seal.key(r)
                if phase == "adapt":
                    policies = [trial["policy"][name] for name in SETTINGS[:2]]
                    scores[k] = [
                        trial["removed"],
                        [[policies[0]], [policies[1]], trial["possible"]],
                    ]
                else:
                    scores[k].append(
                        [trial["scores"]["first"][m][METRICS.index("correct")] for m in SETTINGS]
                    )
        del source, r, trial
    rows = []
    for task in N:
        hs = list(histories(root, task))
        for h, (extra, trials) in zip(hs, unseen(root, task, hs), strict=True):
            k = task, h.index, SEEDS[0]
            path = out / "checkpoints" / f"{task}-{h.index}.json.gz"
            if not path.exists():
                ids, controllers, expected = scores[k]
                removed = set(ids)
                _, raw = context(h, extra)
                if not removed <= raw.sources.keys():
                    raise ValueError("incorrect removal")
                live = Index(s for uid, s in raw.sources.items() if uid not in removed)
                matrix = []
                for request in trials:
                    obs = live.observe(request.q)
                    choices = [choose(obs, policy) for policy in controllers]
                    if choices[2] not in (None, choices[1]):
                        raise ValueError("contradictory replay")
                    matrix.append([int(value == request.label) for value in choices])
                if len(matrix) != TEST or list(map(sum, zip(*matrix))) != expected:
                    raise ValueError("original 40-request totals did not reproduce")
                seal.pack(dict(stamp=stamp, key=k, top=matrix[:SAMPLE]), path)
            record = seal.unpack(path)
            if record["stamp"] != stamp or tuple(record["key"]) != k:
                raise ValueError("stale comparison")
            rows.append(record)
        print("Reconstructed top choices", task, len(rows), flush=True)
    result = dict(
        rows=rows, cpu_s=time.process_time() - c, wall_s=time.perf_counter() - t, peak_bytes=peak()
    )
    seal.pack(result, out / ARCHIVE)


def report(folder, out, write=False):
    lock = json.loads((folder / "verification.json").read_bytes())
    stamp = seal.digest([lock, seal.sha(Path(__file__).read_bytes())])
    data = seal.unpack(out / ARCHIVE)
    if [tuple(x["key"]) for x in data["rows"]] != seal.keys("reader") or any(
        x["stamp"] != stamp for x in data["rows"]
    ):
        raise ValueError("missing or incompatible paired records")
    top = np.array([x["top"] for x in data["rows"]], dtype=int)
    qwen = np.array(reference(folder), dtype=int)
    if top.shape != qwen.shape or top.shape != (sum(N.values()), SAMPLE, 3):
        raise ValueError("wrong paired shape")
    if not np.isin(top, (0, 1)).all():
        raise ValueError("nonbinary outcomes")
    start = 0
    entries = []
    for task, n in N.items():
        a, b = [x[start : start + n].sum(1) for x in (top, qwen)]
        start += n
        measures = dict(
            top_prior=a[:, 0],
            top_full=a[:, 1],
            top_partial=a[:, 2],
            qwen_prior=b[:, 0],
            qwen_full=b[:, 1],
            qwen_partial=b[:, 2],
            top_gain=a[:, 1] - a[:, 0],
            qwen_gain=b[:, 1] - b[:, 0],
            reader_change=b[:, 1] - a[:, 1],
            gain_change=(b[:, 1] - b[:, 0]) - (a[:, 1] - a[:, 0]),
        )
        columns = np.column_stack(list(measures.values()))
        estimates = Bootstrap(task, 1).compute(columns, SAMPLE)
        for (metric, values), estimate in zip(measures.items(), estimates, strict=True):
            entries.append(
                dict(
                    task=task,
                    measure=metric,
                    histories=n,
                    queries=n * SAMPLE,
                    total=int(values.sum()),
                    **interval("rate", estimate),
                )
            )
    path = out / REPORT
    if write:
        write_csv(path, entries)
    else:
        import csv

        with path.open(newline="") as f:
            actual = list(csv.DictReader(f))
        if actual != [{k: str(v) for k, v in r.items()} for r in entries]:
            raise ValueError("paired reader analysis changed")
    print("Matched", len(top) * SAMPLE, "without enriched cases")
    for r in entries:
        if r["measure"] in ("reader_change", "gain_change"):
            print(r["task"], r["measure"], r["rate"], r["rate_lo"], r["rate_hi"])
    return entries


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("runs/public"))
    p.add_argument("--out", type=Path, default=Path("runs/matched"))
    p.add_argument("--run", action="store_true")
    opts = p.parse_args()
    public = Path("evidence")
    if opts.run:
        run(opts.data, public, opts.out)
    report(public, opts.out if opts.run else public, write=opts.run)
