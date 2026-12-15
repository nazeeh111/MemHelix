"""Immutable fit contract and checkpoint integrity for block-boundary resumption."""

import json
import resource
import sys
import time
from pathlib import Path

from memhelix.media import checksum
from memhelix.policy import MODEL_DIR, Manager, digest
from memhelix.store import Memory
from .prepare import save, verify_tree

SEEDS = (11, 23, 37, 53, 71)
FIT = Path(".local/fit")
RUN = Path("runs/qualified")
SCORE = {"gallery": "token_f1", "service": "utility"}
BASEFILES = [
    "memhelix/policy.py",
    "memhelix/reader.py",
    "memhelix/media.py",
    "memhelix/fixtures.py",
    "memhelix/store.py",
    "docs/protocol.md",
    "research/contract.py",
    "research/population.py",
    "research/metrics.py",
    "research/learn.py",
    "research/prepare.py",
    "research/readers.py",
    "memhelix/models/readers.json",
]


def file_hashes(paths):
    return {str(p): checksum(Path(p).read_bytes()) for p in sorted(set(map(str, paths)))}


def check_readers():
    expected = json.loads(Path("results/readers.json").read_text())["sha256"]
    if checksum((MODEL_DIR / "readers.json").read_bytes()) != expected:
        raise ValueError("reader freeze violated")


def clock():
    return time.perf_counter(), time.process_time()


def elapsed(start):
    return {
        "wall_s": time.perf_counter() - start[0],
        "cpu_s": time.process_time() - start[1],
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        * (1 if sys.platform == "darwin" else 1024),
    }


def guard(parent, candidate):
    """A cheap independent hard gate. Its input has no utility labels."""
    with Memory(":memory:", manager=parent) as store:
        old = store.put("chat", "Lantern desk = revokedword")
        x = store.put("task", "Hold voidword for pickup")
        y = store.put("outcome", "voidreceipt", parents=[x])
        store.migrate(candidate)
        new = store.correct(old, "Lantern desk = retainedword")
        store.delete(x)
        for mode in ("selective", "rebuild", "rollback"):
            if mode == "rollback":
                store.rollback(1)
            else:
                store.migrate(candidate, mode=mode)
            store.audit()
            if {r["id"] for r in store.list()} != {new}:
                return False
            for word in ("revokedword", "voidword", "voidreceipt"):
                if store.ask(word)["evidence"]:
                    return False
            if store.inspect(new)["text"] != "Lantern desk = retainedword":
                return False
            for uid in (old, x, y):
                try:
                    store.inspect(uid)
                except KeyError:
                    continue
                return False
    return True


def accept(track, prior, proposal, safe):
    return bool(safe and proposal[SCORE[track]] > prior[SCORE[track]])


class Stages:
    def __init__(self, track, seed, files, fit=FIT, output=RUN):
        if track not in SCORE or seed not in SEEDS:
            raise ValueError("unknown study arm")
        self.seed = seed
        self.track = track
        self.fit = fit
        self.root = output / track / str(seed)
        check_readers()
        self.contract = {
            "seed": seed,
            "track": track,
            "fit": verify_tree(fit),
            "files": file_hashes(BASEFILES + files),
        }
        manifest = self.root / "contract.json"
        if manifest.exists() and json.loads(manifest.read_text()) != self.contract:
            raise ValueError("protocol drift, use a new output directory")
        save(manifest, self.contract)
        self.log = {}

    def stage(self, name, parent, function):
        path = self.root / (name + ".json")
        previous = digest(parent.dump()) if parent else None
        binding = digest([self.contract, previous, name])
        if path.exists():
            row = json.loads(path.read_text())
            supplied = row.pop("checksum")
            if digest(row) != supplied or row["binding"] != binding:
                raise ValueError("checkpoint mismatch " + name)
        else:
            start = clock()
            model, info = function()
            check_readers()
            row = {
                "model": model.dump(),
                "info": info,
                "binding": binding,
                "cost": elapsed(start),
                "parent": previous,
                "key": digest(model.dump()),
            }
            save(path, {**row, "checksum": digest(row)})
        model = Manager.from_data(row["model"])
        self.log[name] = {k: v for k, v in row.items() if k not in {"model", "binding"}}
        print(
            self.track,
            self.seed,
            name,
            row["key"][:9],
            round(row["cost"]["wall_s"], 3),
            row["info"].get("accepted", ""),
            flush=True,
        )
        return model, row["info"]

    def finish(self, models, extra=None):
        save(
            self.root / "complete.json",
            {
                "selected": {k: digest(m.dump()) for k, m in models.items()},
                "log": self.log,
                "extra": extra or {},
            },
        )
