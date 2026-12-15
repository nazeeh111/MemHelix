"""Paired switch experiment against a real SQLite file for every arm and history."""

from __future__ import annotations

import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from memhelix import Memory
from memhelix.fixtures import document, swatch

from .metrics import add_rates, evaluate_probe
from .population import Probe

MODES = ("old", "selective", "rebuild")


def ingest(db, session, ids, index):
    entries = []
    for src in session.sources:
        body, media = src.text, "text/plain"
        links = []
        if src.kind == "image":
            body = swatch(src.text.split(" = ")[1], index * 10 + src.at - 1)
            media = "image/png"
        if src.kind == "document":
            # PDF StandardEncoding renders byte 39 as U+2019. Reverse it only
            # at serialization. The exact re-extraction check below still applies.
            body, media = document(src.text.replace("\u2019", "'")), "application/pdf"
        if src.kind == "outcome":
            links = [ids[f"{src.at - 3}.2"]]
        entries.append(dict(kind=src.kind, body=body, media=media, title=src.title, parents=links))
    created = db.put_session(entries, at=session.sources[0].at)
    for s, uid in zip(session.sources, created, strict=True):
        ids[s.id] = uid
        if db.inspect(uid)["text"] != s.text:
            raise ValueError("live extraction disagrees with the replay")


def probe(db, ids, q):
    typed = Probe(q.question, q.gold, tuple(ids[k] for k in q.support), q.group, q.action)
    start = time.perf_counter_ns()
    result = db.ask(q.question, action=q.action)
    duration = time.perf_counter_ns() - start
    detail = result["citation"]
    if detail and detail["id"] != result["source"]:
        raise ValueError("incorrect citation")
    return evaluate_probe(typed, result), duration


def integrity(db, deleted, corrected, later=None):
    for uid in deleted:
        try:
            db.inspect(uid, raw=True)
        except KeyError:
            continue
        raise AssertionError("withdrawn ID accessible")
    tokens = ["staleoak", "needlerock", "cloveghost"]
    if later is not None:
        tokens.extend(["rainquill", "wrongreef"])
        if (
            db.inspect(later)["text"] != "Cedar room = newreef"
            or later not in db.ask("newreef")["evidence"]
        ):
            raise AssertionError("post-switch correction lost")
    for token in tokens:
        if (
            db.ask(token)["evidence"]
            or db.db.execute("SELECT 1 FROM postings WHERE term=?", (token,)).fetchone()
        ):
            raise AssertionError("residual withdrawn posting")
    if (
        db.inspect(corrected)["text"] != "Atlas room = rightleaf"
        or corrected not in db.ask("rightleaf")["evidence"]
    ):
        raise AssertionError("lost correction")
    return {
        **db.audit(),
        "absent_ids": len(deleted),
        "absent_terms": len(tokens),
        "verified_corrections": 1 + int(later is not None),
    }


@contextmanager
def scratch_db(folder):
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".sqlite", delete=False) as file:
        path = Path(file.name)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


def paired_store(history, index, starter, candidate, mode, missing, folder=None):
    if mode not in MODES:
        raise ValueError("bad arm")
    ids = {}
    with scratch_db(folder) as path:
        with Memory(path, manager=starter) as db:
            start = time.perf_counter_ns()
            for session in history.sessions[:4]:
                ingest(db, session, ids, index)
            db.put("chat", "Orchid rehearsal = Tuesday", at=4)
            old = db.put("chat", "Atlas room = staleoak", at=4)
            withdrawn = db.put("chat", "needlerock", at=4)
            child = db.put("document", "cloveghost", parents=[withdrawn], at=4)
            post = db.put("chat", "rainquill", at=4)
            change = db.put("chat", "Cedar room = wrongreef", at=4)
            dead = (old, withdrawn, child)
            replacement = db.correct(old, "Atlas room = rightleaf", at=4)
            db.delete(withdrawn, at=4)
            ingest_ns = time.perf_counter_ns() - start
            expired = []
            if missing:
                for i in range(4):
                    for j in (i % 2, 3):
                        uid = ids[f"{i}.{j}"]
                        expired.append(uid)
                        db.expire(uid)
            checks = [integrity(db, dead, replacement)]
            prefix = [q for q in history.later if q.gold and set(q.support) <= ids.keys()]
            useful = [q for q in prefix if probe(db, ids, q)[0]["correct"]]
            before = db.storage()
            start, cpu = time.perf_counter_ns(), time.process_time_ns()
            if mode == "old":
                switch = {
                    "scanned": 0,
                    "reused": 0,
                    "rewritten": 0,
                    "excluded": 0,
                    "decoded_bytes": 0,
                }
            else:
                switch = db.migrate(candidate, mode=mode, expected=1)
            wall_ns, cpu_ns = time.perf_counter_ns() - start, time.process_time_ns() - cpu
            after = db.storage()
            checks.append(integrity(db, dead, replacement))
            if not db.inspect(post)["text"] or not db.inspect(change)["text"]:
                raise AssertionError("late controls missing at switch")
            retained = sum(probe(db, ids, q)[0]["correct"] for q in useful)
            start = time.perf_counter_ns()
            for session in history.sessions[4:]:
                ingest(db, session, ids, index)
            db.delete(post, at=8)
            corrected_later = db.correct(change, "Cedar room = newreef", at=8)
            dead = (*dead, post, change)
            db.advance()
            suffix_ns = time.perf_counter_ns() - start
            checks.append(integrity(db, dead, replacement, corrected_later))
            total = Counter()
            timings = []
            remaining = 0
            for q in history.later:
                record, duration = probe(db, ids, q)
                timings.append(duration)
                total.update(record)
                if q in useful:
                    remaining += record["correct"]
            final = db.storage()
            start = time.perf_counter_ns()
            db.rollback(1)
            rollback_ns = time.perf_counter_ns() - start
        with Memory(path) as reopened:
            audit = integrity(reopened, dead, replacement, corrected_later)
            checks.append(audit)
            if audit["retired"] != 5:
                raise ValueError("wrong withdrawal count")
            rolled = sum(probe(reopened, ids, q)[0]["correct"] for q in useful)
        return {
            **add_rates(total),
            "mode": mode,
            "missing": missing,
            "expired": len(expired),
            "before": before,
            "after": after,
            "final": final,
            "ingest_ns": ingest_ns,
            "suffix_ns": suffix_ns,
            "switch": switch,
            "wall_ns": wall_ns,
            "cpu_ns": cpu_ns,
            "rollback_ns": rollback_ns,
            "latencies_ns": timings,
            "prefix_probes": len(prefix),
            "useful": len(useful),
            "retained": retained,
            "remaining": remaining,
            "rolled": rolled,
            "retention": retained / len(useful) if useful else None,
            "later_retention": remaining / len(useful) if useful else None,
            "rollback_retention": rolled / len(useful) if useful else None,
            "withdrawn": len(dead),
            "verified_phases": len(checks),
            "checks": checks,
            "violations": sum(not c["valid"] for c in checks),
        }
