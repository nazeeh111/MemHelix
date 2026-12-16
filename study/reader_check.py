"""Replay four frozen histories through a second local build of the language reader.

This is a software check performed after scoring. It never fits a manager or
chooses a new policy. The primary reader sample and all scores are unchanged.
"""

import argparse
import json
import time
from pathlib import Path

from . import seal
from .choice import ENGINE, MODEL, Reader, reader_hash, transfer
from .data import SEEDS, histories
from .evaluate import unseen
from .run import peak

SUBSET = {"clinc": 0, "bank": 10, "sgd": 15, "studio": 3}
RECEIPT = Path("evidence/reader-repeat.json")


def normalize(row):
    """Discard timings only. Compare prompt token counts as well as choices."""
    clean = seal.stable(row)
    for r in clean["records"]:
        r["calls"] = [x[:3] for x in r["calls"]]
    return clean


def sources():
    freeze = seal.verify()
    parent = json.loads(Path("evidence/training.json").read_bytes())["artifacts"]["adapt"][
        "logical"
    ]
    archive = seal.unpack("evidence/reader.json.gz")
    result = seal.validate(archive, "reader", freeze, parent)
    selected = {
        r["task"]: normalize(r) for r in archive["records"] if r["history"] == SUBSET[r["task"]]
    }
    if set(selected) != set(SUBSET):
        raise ValueError("incomplete transfer subset")
    return dict(freeze=freeze, parent=parent, reader=result, model=MODEL, engine=ENGINE), selected


def summary(data):
    rows = [v for r in data.values() for v in r["records"]]
    calls = [c for row in rows for c in row["calls"]]
    return dict(
        indices=SUBSET,
        seed=SEEDS[0],
        queries=len(rows),
        enriched=sum(int(v["extra"]) for v in rows),
        calls=len(calls),
        prompt_tokens=sum(c[2] for c in calls),
        digest=seal.digest(data),
    )


def repeat(root, out, binary, model):
    t, c = time.perf_counter(), time.process_time()
    contract, reference = sources()
    earlier = seal.unpack("evidence/adapt.json.gz")
    if seal.validate(earlier, "adapt", contract["freeze"]) != contract["parent"]:
        raise ValueError("incompatible policies")
    frozen = {seal.key(r): r for r in earlier["records"]}
    seal.corpus(root, heldout=True)
    reader_hash(model)
    binary_hash = seal.sha(Path(binary).read_bytes())
    stamp = seal.digest([contract, SUBSET, binary_hash])
    runtime = {}
    actual = {}
    runner = Reader(binary, model)
    try:
        for task, ordinal in SUBSET.items():
            file = out / "checkpoints" / (task + ".json.gz")
            if file.exists():
                saved = seal.unpack(file)
                if stamp != saved["stamp"]:
                    raise ValueError("different reader checkpoint")
                current = saved["row"]
            else:
                h = next(h for h in histories(root, task) if h.index == ordinal)
                extra, trials = next(unseen(root, task, [h]))
                current = transfer(h, extra, trials, frozen[task, ordinal, SEEDS[0]], runner)
                seal.pack(dict(stamp=stamp, row=current), file)
            normalized = normalize(current)
            if normalized != reference[task]:
                raise ValueError(f"reader mismatch on {task}")
            actual[task] = normalized
            calls = [c for x in current["records"] for c in x["calls"]]
            runtime[task] = dict(
                calls=len(calls), cpu_s=sum(c[4] for c in calls), wall_s=sum(c[3] for c in calls)
            )
            print("Matched", task, ordinal, len(calls), "calls", flush=True)
    finally:
        runner.close()
    if not actual or seal.verify() != contract["freeze"]:
        raise ValueError("contract divergence")
    receipt = dict(
        input=contract,
        build_sha=binary_hash,
        matched=summary(actual),
        costs=dict(
            inference=runtime,
            python_cpu=time.process_time() - c,
            wall=time.perf_counter() - t,
            python_peak=peak(),
            reader_peak=runner.peak,
            reader_load_cpu=runner.load_cpu,
            reader_load_wall=runner.setup,
        ),
    )
    path = out / RECEIPT.name
    path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    return path


def check(path):
    report = json.loads(Path(path).read_bytes())
    contract, reference = sources()
    if report["input"] != contract or report["matched"] != summary(reference):
        raise ValueError("reader repeat receipt disagrees with published calls")
    print(report["matched"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("runs/public"))
    p.add_argument("--out", type=Path, default=Path("runs/reader-repeat"))
    p.add_argument("--binary", type=Path)
    p.add_argument("--model", type=Path)
    args = p.parse_args()
    if (args.model is None) != (args.binary is None):
        p.error("supply both the model and local inference binary")
    path = RECEIPT if args.model is None else repeat(args.data, args.out, args.binary, args.model)
    check(path)


if __name__ == "__main__":
    main()
