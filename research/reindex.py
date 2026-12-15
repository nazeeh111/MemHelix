"""Post-study control for equal access to retained extractions. No fitting or selection."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from statistics import mean
from unittest.mock import patch

import numpy as np

from memhelix import Memory
from memhelix.media import checksum
from memhelix.policy import digest

from . import migration
from .contract import SEEDS, clock, elapsed
from .freeze import COUNT, RESULTS, model_map, packed, unpack, verify
from .metrics import paired
from .population import generated
from .prepare import save

OUTPUT = RESULTS / "reindex.json.gz"
METRICS = ("utility", "retention", "later_retention", "rollback_retention")


class Rewrite(Memory):
    """Compare two projections inside each throwaway test file, then commit the full one."""

    def _project(self, manager, rev, mode):
        if mode != "selective":
            return super()._project(manager, rev, mode)

        # Dry run on exactly the same source rows. A savepoint restores the starting index.
        self.db.execute("SAVEPOINT retained_extractions")
        old = super()._project(manager, rev, mode)
        selective = self._cards()
        self.db.execute("ROLLBACK TO retained_extractions")
        self.db.execute("RELEASE retained_extractions")

        # The measured full plan includes removal and compilation. It excludes commit and audit.
        start, cpu = time.perf_counter_ns(), time.process_time_ns()
        self.db.execute(
            "DELETE FROM cards WHERE id IN (SELECT id FROM sources WHERE space=?)", (self.space,)
        )
        if (
            self._cards()
            or self.db.execute(
                "SELECT 1 FROM postings p JOIN sources s ON p.id=s.id WHERE s.space=?",
                (self.space,),
            ).fetchone()
        ):
            raise RuntimeError("derived entries remained")
        fresh = super()._project(manager, rev, mode)
        fresh["full_plan_ns"] = time.perf_counter_ns() - start
        fresh["full_cpu_ns"] = time.process_time_ns() - cpu
        if fresh["reused"] or fresh["excluded"] or fresh["rewritten"] != fresh["scanned"]:
            raise RuntimeError("incomplete reconstruction")
        # Card equality includes all source features, search keys, plans, IDs and list order.
        # The materialization revision of a reused posting is deliberately not a search feature.
        fresh["matched_cards"] = selective == self._cards()
        fresh["selective_reused"] = old["reused"]
        return fresh


def reference():
    manifest = json.loads((RESULTS / "receipts.json").read_text())
    path = RESULTS / "migration.json.gz"
    sha = checksum(path.read_bytes())
    if sha != manifest["parts"]["migration"]["sha256"]:
        raise ValueError("archived migration reference changed")
    rows = {
        (case["i"], row["seed"]): row
        for case in unpack(path)
        for row in case["rows"]
        if row["missing"] and row["arm"] == "selective"
    }
    return rows, sha, manifest["freeze"]


def binding(seal, sha):
    return digest([seal, sha, checksum(Path(__file__).read_bytes())])


def load_one(path, key, i):
    item = unpack(path)
    signature = item.pop("checksum")
    if signature != digest(item) or item["binding"] != key or item["i"] != i:
        raise ValueError("wrong control checkpoint")
    return item


def score(shard, shards):
    if not 0 <= shard < shards:
        raise ValueError("invalid shard")
    start = clock()
    frozen, models = verify()
    _, sha, seal = reference()
    if seal != frozen["digest"]:
        raise ValueError("migration ledger has the wrong seal")
    key = binding(seal, sha)
    dest = Path("runs/reindex") / key
    dest.mkdir(parents=True, exist_ok=True)
    choices = {s: model_map(frozen, models, "service", s) for s in SEEDS}
    setup = elapsed(start)
    for i in range(shard, COUNT["migration"], shards):
        path = dest / f"{i:04}.json.gz"
        if path.exists():
            load_one(path, key, i)
            continue
        t = clock()
        history = generated(frozen["spec"]["namespace"] + "-switch", i)
        rows = []
        # Use exactly the archived prefix, suffix, verification phases, reader and budgets.
        with patch.object(migration, "Memory", Rewrite):
            for seed, m in choices.items():
                row = migration.paired_store(
                    history, i, m["E0"], m["recursive"], "selective", True, folder=dest
                )
                if "matched_cards" not in row["switch"]:
                    raise RuntimeError("control did not run")
                row["mode"] = row["switch"]["mode"] = "from_extractions"
                rows.append({"seed": seed, "arm": "from_extractions", **row})
        item = {
            "binding": key,
            "i": i,
            "rows": rows,
            "cost": elapsed(t),
            "setup": setup if i == shard else None,
        }
        temp = path.with_suffix(".part")
        temp.write_bytes(packed({**item, "checksum": digest(item)}))
        temp.replace(path)
        print("reindex", i, "saved", elapsed(t)["wall_s"], flush=True)


def summarize(records):
    baseline, sha, seal = reference()
    key = binding(seal, sha)
    if len(records) != COUNT["migration"] or any(
        r["i"] != i or r["binding"] != key or [t["seed"] for t in r["rows"]] != list(SEEDS)
        for i, r in enumerate(records)
    ):
        raise ValueError("wrong history, seed or evaluator")
    pairs = [(baseline[r["i"], t["seed"]], t) for r in records for t in r["rows"]]
    for a, b in pairs:
        if b["expired"] != 8 or b["violations"] or a["useful"] != b["useful"]:
            raise ValueError("inconsistent starting conditions or failed integrity check")
        if a["switch"]["reused"] != b["switch"]["selective_reused"]:
            raise ValueError("prior switch did not reproduce")
        if b["switch"]["scanned"] != b["switch"]["rewritten"] or b["switch"]["decoded_bytes"]:
            raise ValueError("wrong reconstruction type")
    contrasts = {}
    for metric in METRICS:
        x, y = [np.array([p[j][metric] for p in pairs]).reshape(-1, len(SEEDS)).T for j in (0, 1)]
        contrasts[metric] = paired(x, y) | {"full_mean": float(y.mean())}
    counts = (
        "correct",
        "action_ok",
        "answer_ok",
        "retained",
        "remaining",
        "rolled",
        "abstain",
        "unsupported",
        "hit",
        "positive",
        "negative",
        "checks",
    )
    costs = [c for r in records for c in (r["setup"], r["cost"]) if c]
    rows = [b for a, b in pairs]

    def latency(ns):
        med, high = np.percentile(ns, [50, 95]) / 1e6
        return {"median_ms": float(med), "p95_ms": float(high)}

    return {
        "freeze": seal,
        "migration_sha256": sha,
        "binding": key,
        "cases": len(pairs),
        "same_ordered_cards": sum(t["switch"]["matched_cards"] for t in rows),
        "same_counts": sum(all(a[k] == b[k] for k in counts) for a, b in pairs),
        "retired_id_checks": sum(c["absent_ids"] for t in rows for c in t["checks"]),
        "replacement_checks": sum(c["verified_corrections"] for t in rows for c in t["checks"]),
        "rewritten": mean(t["switch"]["rewritten"] for t in rows),
        "selective_writes": mean(a["switch"]["rewritten"] for a, b in pairs),
        "selective_minus_full": contrasts,
        "cost": {
            "cpu_s": sum(c["cpu_s"] for c in costs),
            "wall_s": sum(c["wall_s"] for c in costs),
            "peak_rss_bytes": max(c["peak_rss_bytes"] for c in costs),
            "full_plan": latency([t["switch"]["full_plan_ns"] for t in rows]),
            "full_plan_cpu": latency([t["switch"]["full_cpu_ns"] for t in rows]),
            "both_plans_and_commit": latency([t["wall_ns"] for t in rows]),
            "reads": latency([n for t in rows for n in t["latencies_ns"]]),
            "final_file_bytes": mean(t["final"]["database_bytes"] for t in rows),
        },
    }


def collect():
    _, sha, seal = reference()
    key = binding(seal, sha)
    folder = Path("runs/reindex") / key
    records = [load_one(folder / f"{i:04}.json.gz", key, i) for i in range(COUNT["migration"])]
    report = summarize(records)
    OUTPUT.write_bytes(packed(records))
    report["sha256"] = checksum(OUTPUT.read_bytes())
    save(RESULTS / "reindex.json", report)
    print(report)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    p.add_argument("--collect", action="store_true")
    args = p.parse_args()
    if not args.collect:
        score(args.shard, args.shards)
    if args.collect or args.shards == 1:
        collect()
