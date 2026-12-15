"""Separate training, held-out evaluation and reader-transfer processes."""

from __future__ import annotations

import argparse
import atexit
import concurrent.futures
import json
import multiprocessing
import platform
import resource
import time
from pathlib import Path

import numpy as np

from . import seal
from .choice import Reader, reader_hash, transfer
from .data import SEEDS, N, histories

MODEL = None


def init_reader(binary, model):
    global MODEL
    MODEL = Reader(binary, model)
    atexit.register(MODEL.close)


def peak():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if platform.system() == "Darwin" else 1024
    )


def job(phase, path, stamp, h, seed, extra, questions, earlier):
    t, c = time.perf_counter(), time.process_time()
    if phase == "adapt":
        from .adapt import adapt

        row = adapt(h, seed)
    elif phase == "score":
        from .evaluate import score_task

        row = score_task(h, extra, questions, earlier)
    else:
        row = transfer(h, extra, questions, earlier, MODEL)
    row["runtime"] = {
        "cpu": time.process_time() - c,
        "wall": time.perf_counter() - t,
        "peak": peak(),
    }
    if MODEL is not None:
        row["runtime"]["load"] = MODEL.setup
        row["runtime"]["load_cpu"] = MODEL.load_cpu
        row["runtime"]["reader_peak"] = MODEL.peak
        MODEL.load_cpu = 0
        MODEL.setup = 0
    seal.pack({"stamp": stamp, "row": row}, path)
    return seal.key(row)


def inputs(phase, root):
    for task in N:
        streams = list(histories(root, task))
        if len(streams) != N[task]:
            raise ValueError("incomplete training partition")
        if phase == "adapt":
            yield from ((h, None, None) for h in streams)
        else:
            from .evaluate import unseen

            for h, (extra, trials) in zip(streams, unseen(root, task, streams), strict=True):
                yield h, extra, trials


def checkpoint(folder, key):
    task, i, seed = key
    return folder / f"{task}-{i:03d}-{seed:03d}.json.gz"


def read(path, stamp, k):
    item = seal.unpack(path)
    if item["stamp"] != stamp or seal.key(item["row"]) != k:
        raise ValueError("stale checkpoint, choose an empty output location")
    return item["row"]


def run(a):
    t, c = time.perf_counter(), time.process_time()
    freeze = seal.verify()
    parent = None
    prior = {}
    if a.phase != "adapt":
        src = a.training or (a.out / "adapt.json.gz")
        training = seal.unpack(src)
        parent = seal.validate(training, "adapt", freeze)
        prior = {seal.key(row): row for row in training["records"]}
    output = a.out / f"{a.phase}.json.gz"
    if output.exists():
        print(
            "Verified complete",
            a.phase,
            seal.validate(seal.unpack(output), a.phase, freeze, parent),
        )
        return
    seal.corpus(a.data, heldout=a.phase != "adapt")
    kwargs = {}
    if a.phase == "reader":
        if not a.binary or not a.model:
            raise ValueError("supply model and compiled binary")
        reader_hash(a.model)
        kwargs = dict(initializer=init_reader, initargs=(a.binary, a.model))
    stamp = seal.digest([freeze, a.phase, parent])
    expected = seal.keys(a.phase)
    folder = a.out / "checkpoints" / a.phase
    folder.mkdir(parents=True, exist_ok=True)
    pending = {}
    saved = 0
    ctx = multiprocessing.get_context("spawn")
    with concurrent.futures.ProcessPoolExecutor(
        max_workers=a.jobs, mp_context=ctx, **kwargs
    ) as pool:
        for h, extra, questions in inputs(a.phase, a.data):
            for seed in SEEDS[:1] if a.phase == "reader" else SEEDS:
                k = h.task, h.index, seed
                path = checkpoint(folder, k)
                if path.exists():
                    read(path, stamp, k)
                    saved += 1
                    continue
                task = pool.submit(
                    job, a.phase, path, stamp, h, seed, extra, questions, prior.get(k)
                )
                pending[task] = k
        print(f"Scheduled {len(pending)}. Reused {saved}.", flush=True)
        for n, future in enumerate(concurrent.futures.as_completed(pending), 1):
            try:
                if future.result() != pending[future]:
                    raise ValueError("wrong job key")
            except BaseException:
                for f in pending:
                    f.cancel()
                print("Failed", pending[future], flush=True)
                raise
            print(
                f"{a.phase} {saved + n}/{len(expected)} {pending[future]} {time.perf_counter() - t:.1f}s",
                flush=True,
            )
    if seal.verify() != freeze:
        raise RuntimeError("freeze changed while running")
    rows = [read(checkpoint(folder, k), stamp, k) for k in expected]
    obj = dict(
        freeze=freeze,
        parent=parent,
        phase=a.phase,
        records=rows,
        result=seal.logical_result(a.phase, rows),
    )
    obj["cost"] = {
        "phase_wall": time.perf_counter() - t,
        "coordinator_cpu": time.process_time() - c,
        "workers": a.jobs,
        "reused": saved,
        "python": platform.python_version(),
        "platform": [platform.system(), platform.machine()],
        "numpy": np.__version__,
        "peak": peak(),
    }
    seal.pack(obj, output)
    print(
        "Verified",
        a.phase,
        seal.validate(seal.unpack(output), a.phase, freeze, parent),
        json.dumps(obj["cost"]),
        flush=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("adapt", "score", "reader"))
    p.add_argument("--data", type=Path, default=Path("runs/public"))
    p.add_argument("--out", type=Path, default=Path("runs/controlled"))
    p.add_argument("--training", type=Path)
    p.add_argument("--model", type=Path)
    p.add_argument("--binary", type=Path)
    p.add_argument("--jobs", type=int, default=2)
    run(p.parse_args())


if __name__ == "__main__":
    main()
