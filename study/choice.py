"""Reader transfer. One constrained, frozen next-token prediction per distinct evidence list."""

from __future__ import annotations

import hashlib
import subprocess
import time
from pathlib import Path

from memhelix.evolution.index import Index

from .evaluate import context, metrics

MODEL = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"
ENGINE = "1579b02545274244eb159d204218d8dfab37baf0"
SAMPLE = 4
CONTROLS = (
    "supervised",
    "fresh",
    "retain",
    "cautious",
    "optimistic",
    "one_pass",
    "fixed_proposer",
    "cited",
)


def reader_hash(path):
    with Path(path).open("rb") as stream:
        found = hashlib.file_digest(stream, "sha256").hexdigest()
    if found != MODEL:
        raise ValueError("incorrect reader hash")
    return found


class Reader:
    def __init__(self, binary, model):
        start = time.perf_counter()
        self.proc = subprocess.Popen(
            [str(Path(binary).resolve()), str(Path(model).resolve())],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf8",
        )
        result = self.proc.stdout.readline().split()
        if len(result) != 2 or result[0] != "ready":
            raise RuntimeError("reader failed to initialize")
        self.setup = time.perf_counter() - start
        self.load_cpu = float(result[1])
        self.peak = 0

    def close(self):
        self.proc.stdin.close()
        self.proc.stdout.close()
        if self.proc.wait() != 0:
            raise RuntimeError("reader closed with errors")

    def pick(self, prompt, n):
        self.proc.stdin.write(f"{n}\t{prompt}\n")
        self.proc.stdin.flush()
        values = self.proc.stdout.readline().split()
        if len(values) != 5:
            raise RuntimeError("reader returned no score")
        i, tokens, wall, cpu, rss = values
        self.peak = max(self.peak, int(rss))
        if not 0 <= int(i) < n:
            raise ValueError("invalid option")
        return int(i), int(tokens), float(wall), float(cpu)


def clean(text, limit):
    line = " ".join(text.replace("<", " ").replace(">", " ").replace("_", " ").split())
    return line.encode("ascii", "replace").decode()[:limit]


def prompt(task, index, q, ids):
    items = {}
    for uid in ids:
        e = index.sources[uid]
        if e.at >= q.at or e.scope != q.scope:
            raise ValueError("unavailable evidence")
        items.setdefault(e.value, e)
    intent = task in ("bank", "clinc")
    instruction = (
        "Select the intent using the examples."
        if intent
        else "Pick the current user slot value from earlier turns."
        if task == "sgd"
        else "Select the requested print color from the records."
    )
    lines = [f"Request: {clean(q.text, 96)}. {instruction}"]
    for i, (label, item) in enumerate(items.items()):
        role = "Example" if intent else item.role
        lines.append(f"{'ABC'[i]}. {clean(label, 46)} ({role}: {clean(item.text, 68)})")
    lines.append(f"{'ABCD'[len(items)]}. unknown. Answer with one letter.")
    return " ".join(lines), list(items) + [""]


def transfer(h, extra, trials, receipt, reader):
    """The same independent questions for every controller, with a separate enriched stratum."""
    stage = receipt["scenarios"]["random"]
    inputs, raw = context(h, extra)
    dead = set(stage["removed"])
    after = Index([s for s in (*inputs, *extra) if s.uid not in dead])
    records = []
    enriched = False
    for ordinal, t in enumerate(trials):
        obs = after.observe(t.q)

        def hits(p):
            return obs.hits[int(p[obs.state])]

        choices = {hits(p) for p in stage["possible"]}
        if ordinal >= SAMPLE:
            if enriched or len(choices) == 1:
                continue
            enriched = True
        calls = []
        cache = {}

        def ask(index, ids):
            if not ids:
                return ""
            if ids not in cache:
                text, options = prompt(h.task, index, t.q, ids)
                picked, tokens, wall, cpu = reader.pick(text, len(options))
                calls.append([len(options), picked, tokens, wall, cpu])
                cache[ids] = options[picked]
            return cache[ids]

        old = raw.observe(t.q)
        old_p = stage["policy"]["retain"]
        before = ask(raw, old.hits[int(old_p[old.state])])
        actions = {k: ask(after, hits(stage["policy"][k])) for k in CONTROLS}
        sets = {
            "consistent": stage["possible"],
            "terminal_4": stage["trajectory"]["terminal"][-1]["p"],
            "uniform_4": stage["trajectory"]["uniform"][-1]["p"],
        }
        for name, policies in sets.items():
            supported = {ask(after, hits(p)) for p in policies}
            actions[name] = next(iter(supported)) if len(supported) == 1 else None
            if actions[name] is not None and actions[name] != actions["fresh"]:
                raise ValueError("false reader-transfer certificate")
        values = {s.value for s in after.scopes.get(t.q.scope, {}).values() if s.at < t.q.at}
        counts = {
            k: [int(v) for v in metrics(y, t.label, actions["fresh"], before, values, t.conflict)]
            for k, y in actions.items()
        }
        records.append(
            dict(
                ordinal=ordinal,
                extra=ordinal >= SAMPLE,
                lists=len(choices),
                scores=counts,
                calls=calls,
            )
        )
    return dict(task=h.task, history=h.index, seed=receipt["seed"], records=records)
