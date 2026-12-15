"""Exercise on-disk SDK operations on generated inputs. No language-model inference."""

import argparse
import json
import tempfile
import time
from pathlib import Path

from memhelix.evolution import Manager
from memhelix.evolution.demo import batch

from .costs import summary


def profile(path, n):
    clocks = {}

    def timed(name, fn, *args, **kwargs):
        t, c = time.perf_counter_ns(), time.process_time_ns()
        value = fn(*args, **kwargs)
        elapsed = [(time.process_time_ns() - c) * 1e-6, (time.perf_counter_ns() - t) * 1e-6]
        clocks.setdefault(name, []).append(elapsed)
        return value

    with timed("create", Manager, path) as m:
        records = []
        for i in range(n // 4):
            scope = f"order-{i}"
            color = ("green", "blue", "pink", "teal")[i % 4]
            request, sample, received, quote = timed("ingest_four", batch, m, scope, color)
            records.append((request, sample, received, quote))
            if i % 8 == 7:
                timed("seal", m.seal)
            else:
                decision = timed(
                    "issue", m.issue, "finish", scope=scope, split="fit" if i % 8 < 4 else "gate"
                )
                timed("deliver", m.deliver, decision["uid"], label=color, parents=[received])
        size = path.stat().st_size
        for k in range(256):
            timed("serve", m.answer, "finish", scope=f"order-{k % (n // 4)}")
        request = records[-1][0]
        old = records[-1][2]
        updated = timed(
            "correct",
            m.correct,
            old,
            "outcome",
            b"Print yellow",
            value="yellow",
            parents=[request],
            scope=f"order-{n // 4 - 1}",
        )
        withdrawal = timed("withdraw", m.withdraw, records[0][1])
        timed("rebuild", m.rebuild)
        timed("rollback", m.rollback, 0)
        timed("restore", m.rollback, n // 32)
        timed("validate", m.validate)
    with timed("reopen", Manager, path) as m:
        live = m.inspect()
        if (
            old in live["inputs"]
            or records[0][2] in live["inputs"]
            or updated not in live["inputs"]
        ):
            raise RuntimeError("reopened source set differs")
        if m.original(updated) != b"Print yellow":
            raise RuntimeError("missing correction")
        page_size = m.db.execute("PRAGMA page_size").fetchone()[0]
        pages = m.db.execute("PRAGMA page_count").fetchone()[0]
        free = m.db.execute("PRAGMA freelist_count").fetchone()[0]
        if size <= 0 or pages * page_size != path.stat().st_size:
            raise RuntimeError("database size mismatch")
    return dict(
        sources=n,
        lessons=n // 4 * 7 // 8,
        rounds=n // 32,
        before_bytes=size,
        after_bytes=pages * page_size,
        free_bytes=free * page_size,
        work=withdrawal["work"],
        measurements={
            k: {unit: summary(a[i] for a in items) for i, unit in enumerate(("cpu_ms", "wall_ms"))}
            for k, items in clocks.items()
        },
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path("runs/profile.json"))
    args = p.parse_args()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    values = []
    with tempfile.TemporaryDirectory() as t:
        for n in (32, 128, 512):
            record = profile(Path(t) / f"service{n}.sqlite", n)
            values.append(record)
            print(n, record["before_bytes"], record["measurements"]["serve"], flush=True)
            args.output.write_text(json.dumps(values, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
