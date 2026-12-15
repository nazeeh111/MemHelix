"""One transactional validity boundary for sources, lineage and materialized postings."""

from __future__ import annotations

import base64
import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from threading import RLock

from .media import checksum, decode
from .policy import Card, Manager, Source, digest
from .reader import get_reader, query_terms, rank

SCHEMA = """
CREATE TABLE IF NOT EXISTS spaces(
    space TEXT PRIMARY KEY, clock INTEGER NOT NULL, rev INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS models(
    hash TEXT PRIMARY KEY, weights TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS revisions(
    space TEXT NOT NULL, rev INTEGER NOT NULL, base INTEGER NOT NULL,
    model TEXT NOT NULL REFERENCES models(hash), mode TEXT NOT NULL,
    at INTEGER NOT NULL, stats TEXT NOT NULL, PRIMARY KEY(space,rev)
);
CREATE TABLE IF NOT EXISTS sources(
    id TEXT PRIMARY KEY, space TEXT NOT NULL REFERENCES spaces(space),
    kind TEXT NOT NULL, title TEXT NOT NULL, body BLOB, media TEXT NOT NULL,
    sha TEXT NOT NULL, evidence TEXT NOT NULL, locator TEXT NOT NULL,
    at INTEGER NOT NULL, updated INTEGER NOT NULL, UNIQUE(space,sha)
);
CREATE INDEX IF NOT EXISTS source_by_space ON sources(space,at);
CREATE TABLE IF NOT EXISTS parents(
    child TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    parent TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    PRIMARY KEY(child,parent)
);
CREATE INDEX IF NOT EXISTS by_parent ON parents(parent);
CREATE TABLE IF NOT EXISTS retired(
    space TEXT NOT NULL, id TEXT NOT NULL, sha TEXT NOT NULL, reason TEXT NOT NULL,
    at INTEGER NOT NULL, successor TEXT, PRIMARY KEY(space,id), UNIQUE(space,sha)
);
CREATE TABLE IF NOT EXISTS cards(
    id TEXT PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,
    plan TEXT NOT NULL, signature TEXT NOT NULL, written INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS postings(
    term TEXT NOT NULL, id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    PRIMARY KEY(term,id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS by_card ON postings(id);
PRAGMA user_version=1;
"""


def _source(row):
    return Source(
        row["id"],
        row["kind"],
        row["evidence"],
        row["at"],
        row["title"],
        updated=bool(row["updated"]),
    )


class Memory:
    """One trusted local workspace. Logical time records availability, never event backdating."""

    def __init__(self, path: str | Path, space="default", manager: Manager | None = None):
        if not isinstance(space, str) or not re.fullmatch(r"[\w.-]{1,96}", space):
            raise ValueError("invalid space")
        self.space = space
        self._lock = RLock()
        self._models = {}
        self.db = sqlite3.connect(path, isolation_level=None, timeout=15, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA secure_delete=ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if (
            (version == 0 and tables)
            or version not in (0, 1)
            or (version and "spaces" not in tables)
        ):
            self.db.close()
            raise ValueError("unrecognized database, refusing to initialize")
        if not version:
            self.db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + "\nCOMMIT;")
        with self._tx(True):
            if not self.db.execute("SELECT 1 FROM spaces WHERE space=?", (space,)).fetchone():
                self.db.execute("INSERT INTO spaces VALUES (?,0,1)", (space,))
                self._save(manager or Manager.load(), 1, 0, "initial", {})
            elif manager and self._manager().dump() != manager.dump():
                raise ValueError("use migrate to change an existing manager")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        with self._lock:
            self.db.close()

    @contextmanager
    def _tx(self, write=False):
        with self._lock:
            self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise

    def _state(self):
        return tuple(
            self.db.execute("SELECT clock,rev FROM spaces WHERE space=?", (self.space,)).fetchone()
        )

    def _time(self, at):
        clock, _ = self._state()
        at = clock + 1 if at is None else at
        if type(at) is not int or not clock <= at < 2**62:
            raise ValueError("availability must be monotone")
        self.db.execute("UPDATE spaces SET clock=? WHERE space=?", (at, self.space))
        return at

    def _save(self, manager, rev, base, mode, stats):
        data = manager.dump()
        key = digest(data)
        self.db.execute("INSERT OR IGNORE INTO models VALUES (?,?)", (key, json.dumps(data)))
        self.db.execute(
            "INSERT INTO revisions VALUES (?,?,?,?,?,?,?)",
            (self.space, rev, base, key, mode, self._state()[0], json.dumps(stats)),
        )
        self.db.execute("UPDATE spaces SET rev=? WHERE space=?", (rev, self.space))
        return key

    def _manager(self, rev=None):
        rev = self._state()[1] if rev is None else rev
        row = self.db.execute(
            "SELECT model FROM revisions WHERE space=? AND rev=?", (self.space, rev)
        ).fetchone()
        if not row:
            raise KeyError("revision missing")
        key = row[0]
        if key not in self._models:
            data = json.loads(
                self.db.execute("SELECT weights FROM models WHERE hash=?", (key,)).fetchone()[0]
            )
            if digest(data) != key:
                raise ValueError("manager digest mismatch")
            self._models[key] = Manager.from_data(data)
        return self._models[key]

    def _row(self, uid):
        row = self.db.execute(
            "SELECT * FROM sources WHERE id=? AND space=?", (uid, self.space)
        ).fetchone()
        if row is None:
            raise KeyError("no live source in this space")
        return row

    def _parents(self, uid):
        return [
            r[0]
            for r in self.db.execute(
                "SELECT parent FROM parents WHERE child=? ORDER BY parent", (uid,)
            )
        ]

    def _cards(self, match=None):
        sql = """SELECT s.id,s.kind,s.title,s.evidence,s.at,s.updated,c.plan,p.term
                 FROM sources s JOIN cards c ON s.id=c.id LEFT JOIN postings p ON c.id=p.id
                 WHERE s.space=?"""
        args = [self.space]
        if match is not None:
            if not match:
                return []
            sql += (
                " AND s.id IN (SELECT id FROM postings WHERE term IN ("
                + ",".join("?" for _ in match)
                + "))"
            )
            args.extend(match)
        rows = self.db.execute(sql + " ORDER BY s.at,s.rowid", args)
        cards = {}
        for row in rows:
            if row["id"] not in cards:
                cards[row["id"]] = (_source(row), row["plan"], set())
            if row["term"] is not None:
                cards[row["id"]][2].add(row["term"])
        return [Card(s, p, frozenset(keys)) for s, p, keys in cards.values()]

    def _materialize(self, card, rev, force=False):
        uid = card.source.id
        sig = digest([card.plan, sorted(card.keys)])
        old = self.db.execute("SELECT signature FROM cards WHERE id=?", (uid,)).fetchone()
        if not force and old and old[0] == sig:
            return 0
        self.db.execute("DELETE FROM cards WHERE id=?", (uid,))
        self.db.execute("INSERT INTO cards VALUES (?,?,?,?)", (uid, card.plan, sig, rev))
        self.db.executemany(
            "INSERT INTO postings VALUES (?,?)", ((key, uid) for key in sorted(card.keys))
        )
        return 1

    def _put(self, kind, body, media, title, parents, at, updated=False):
        if isinstance(body, str):
            body = body.encode()
        text, loc = decode(kind, body, media, title)
        sha = checksum(body)
        if self.db.execute(
            "SELECT 1 FROM retired WHERE space=? AND sha=?", (self.space, sha)
        ).fetchone():
            raise ValueError("withdrawn source cannot be replayed")
        if self.db.execute(
            "SELECT 1 FROM sources WHERE space=? AND sha=?", (self.space, sha)
        ).fetchone():
            raise ValueError("duplicate source bytes in space")
        if not isinstance(parents, (list, tuple)) or len(set(parents)) != len(parents):
            raise ValueError("expected distinct parent IDs")
        ancestors = [self._row(p) for p in parents]
        if kind == "outcome" and not any(r["kind"] == "task" and r["at"] < at for r in ancestors):
            raise ValueError("a delayed outcome needs an earlier live task")
        live = self._cards()
        if not set(parents) <= {c.source.id for c in live}:
            raise ValueError("parent unavailable in this revision")
        uid = uuid.uuid4().hex
        source = Source(uid, kind, text, at, title, updated=updated)
        card = self._manager().write([source], [c for c in live if c.source.at < at])[0]
        self.db.execute(
            "INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (uid, self.space, kind, title, body, media, sha, text, json.dumps(loc), at, updated),
        )
        self.db.executemany("INSERT INTO parents VALUES (?,?)", ((uid, p) for p in parents))
        self._materialize(card, self._state()[1])
        return uid

    def put(self, kind, body, *, media="text/plain", title="", parents=(), at=None):
        with self._tx(True):
            return self._put(kind, body, media, title, parents, self._time(at))

    def put_session(self, entries, *, at=None):
        """Commit a session atomically. All writers see the same strictly earlier prefix."""
        if not isinstance(entries, (list, tuple)) or not entries:
            raise ValueError("expected at least one entry")
        with self._tx(True):
            when = self._time(at)
            ids = []
            for entry in entries:
                if not isinstance(entry, dict) or set(entry) - {
                    "kind",
                    "body",
                    "media",
                    "title",
                    "parents",
                }:
                    raise ValueError("unexpected session entry")
                ids.append(
                    self._put(
                        entry["kind"],
                        entry["body"],
                        entry.get("media", "text/plain"),
                        entry.get("title", ""),
                        entry.get("parents", ()),
                        when,
                    )
                )
            return ids

    def advance(self, at=None):
        with self._tx(True):
            return self._time(at)

    def _invalidate(self, uid, reason, at):
        self._row(uid)
        ids = [
            r[0]
            for r in self.db.execute(
                """
            WITH RECURSIVE closure(id) AS (
              SELECT ? UNION SELECT p.child FROM parents p JOIN closure c ON p.parent=c.id
            ) SELECT id FROM closure""",
                (uid,),
            )
        ]
        for item in ids:
            row = self._row(item)
            self.db.execute(
                "INSERT INTO retired VALUES (?,?,?,?,?,NULL)",
                (self.space, item, row["sha"], reason if item == uid else "derived", at),
            )
            self.db.execute("DELETE FROM sources WHERE id=? AND space=?", (item, self.space))
        # Surviving plans can depend on the old prefix even if their text did not.
        self._project(self._manager(), self._state()[1], "survivors")
        return ids

    def delete(self, uid, *, at=None):
        with self._tx(True):
            return self._invalidate(uid, "deleted", self._time(at))

    def correct(self, uid, body, *, media=None, title=None, parents=None, at=None):
        with self._tx(True):
            row = self._row(uid)
            links = self._parents(uid) if parents is None else parents
            if isinstance(body, str):
                body = body.encode()
            same_bytes = checksum(body) == row["sha"]
            if (
                same_bytes
                and (title is None or title == row["title"])
                and (media is None or media == row["media"])
                and sorted(links) == self._parents(uid)
            ):
                return uid
            when = self._time(at)
            self._invalidate(uid, "corrected", when)
            if same_bytes:
                # Transfer content ownership only in this explicit, atomic metadata correction.
                self.db.execute(
                    "UPDATE retired SET sha=? WHERE space=? AND id=?",
                    ("transferred:" + uid, self.space, uid),
                )
            new = self._put(
                row["kind"],
                body,
                media or row["media"],
                row["title"] if title is None else title,
                links,
                when,
                True,
            )
            self.db.execute(
                "UPDATE retired SET successor=? WHERE space=? AND id=?", (new, self.space, uid)
            )
            return new

    def expire(self, uid):
        """Simulate loss of raw bytes, retaining extracted evidence. Use delete to forget."""
        with self._tx(True):
            self._row(uid)
            self.db.execute("UPDATE sources SET body=NULL WHERE id=?", (uid,))

    def _project(self, manager, rev, mode):
        prefix, ready = [], set()
        counts = dict(scanned=0, reused=0, rewritten=0, excluded=0, decoded_bytes=0)
        rows = self.db.execute(
            """SELECT s.*,c.plan FROM sources s LEFT JOIN cards c ON c.id=s.id
                                  WHERE s.space=? ORDER BY s.at,s.rowid""",
            (self.space,),
        ).fetchall()
        for row in rows:
            uid = row["id"]
            counts["scanned"] += 1
            if (
                (mode == "rebuild" and row["body"] is None)
                or (mode == "survivors" and row["plan"] is None)
                or not set(self._parents(uid)) <= ready
            ):
                self.db.execute("DELETE FROM cards WHERE id=?", (uid,))
                counts["excluded"] += 1
                continue
            source = _source(row)
            if mode == "rebuild":
                body = row["body"]
                text, loc = decode(row["kind"], body, row["media"], row["title"])
                if (
                    checksum(body) != row["sha"]
                    or text != source.text
                    or loc != json.loads(row["locator"])
                ):
                    raise ValueError("source or extractor drift")
                counts["decoded_bytes"] += len(body)
            card = manager.write([source], [c for c in prefix if c.source.at < source.at])[0]
            changed = self._materialize(card, rev, force=mode == "rebuild")
            counts["rewritten" if changed else "reused"] += 1
            prefix.append(card)
            ready.add(uid)
        return counts

    def _switch(self, manager, mode, expected, base=None):
        _, current = self._state()
        if expected is not None and expected != current:
            raise ValueError("stale revision")
        if mode not in {"selective", "rebuild", "rollback"}:
            raise ValueError("invalid migration mode")
        if not isinstance(manager, Manager):
            raise ValueError("expected a Manager")
        manager = Manager.from_data(manager.dump())
        rev = current + 1
        start = time.perf_counter_ns()
        stats = self._project(manager, rev, mode)
        stats["plan_ns"] = time.perf_counter_ns() - start
        key = self._save(manager, rev, current if base is None else base, mode, stats)
        return {"revision": rev, "model": key, "mode": mode, **stats}

    def migrate(self, manager, *, mode="selective", expected=None):
        if mode not in {"selective", "rebuild"}:
            raise ValueError("invalid migration mode")
        with self._tx(True):
            return self._switch(manager, mode, expected)

    def rollback(self, revision, *, expected=None):
        """Recompile an earlier policy over current sources, never restore a database snapshot."""
        with self._tx(True):
            return self._switch(self._manager(revision), "rollback", expected, revision)

    def _inspect(self, uid, raw=False):
        row = self._row(uid)
        body = row["body"]
        if body is not None and checksum(body) != row["sha"]:
            raise ValueError("source digest mismatch")
        card = self.db.execute("SELECT * FROM cards WHERE id=?", (uid,)).fetchone()
        keys = [
            r[0]
            for r in self.db.execute("SELECT term FROM postings WHERE id=? ORDER BY term", (uid,))
        ]
        return {
            "id": uid,
            "kind": row["kind"],
            "title": row["title"],
            "available": row["at"],
            "updated": bool(row["updated"]),
            "text": row["evidence"],
            "media": row["media"],
            "sha256": row["sha"],
            "locator": json.loads(row["locator"]),
            "parents": self._parents(uid),
            "raw_available": body is not None,
            "body_b64": base64.b64encode(body).decode() if raw and body is not None else None,
            "plan": card["plan"] if card else None,
            "keys": keys,
            "materialized_at_revision": card["written"] if card else None,
            "revision": self._state()[1],
        }

    def inspect(self, uid, *, raw=False):
        with self._tx():
            return self._inspect(uid, raw)

    def verify(self, uid, body):
        with self._tx():
            row = self._row(uid)
            if checksum(body) != row["sha"]:
                return False
            text, loc = decode(row["kind"], body, row["media"], row["title"])
            return text == row["evidence"] and loc == json.loads(row["locator"])

    def list(self):
        with self._tx():
            return [
                dict(r)
                for r in self.db.execute(
                    """
                SELECT s.id,s.kind,s.at,s.title,s.updated,c.plan,s.body IS NOT NULL AS raw_available
                FROM sources s LEFT JOIN cards c ON c.id=s.id WHERE space=? ORDER BY s.at,s.rowid
                """,
                    (self.space,),
                )
            ]

    def revisions(self):
        with self._tx():
            history = []
            for r in self.db.execute(
                "SELECT * FROM revisions WHERE space=? ORDER BY rev", (self.space,)
            ):
                model = self._manager(r["rev"])
                history.append(
                    {
                        **dict(r),
                        "stats": json.loads(r["stats"]),
                        "recipe": asdict(model.recipe),
                        "rule": model.rule,
                    }
                )
            return history

    def ask(self, question, *, action=False, reader="linear"):
        if not isinstance(question, str) or not 0 < len(question.strip()) <= 1024:
            raise ValueError("expected 1 to 1024 query characters")
        with self._tx():
            now, rev = self._state()
            m = self._manager()
            keys = query_terms(question, m.recipe)
            cards = self._cards(None if m.rule == "bm25" else keys)
            hits = rank(question, cards, m.recipe, now, m.rule)
            result = get_reader(reader).answer(question, hits, now, action=action)
            result["revision"] = rev
            result["clock"] = now
            result["reader"] = reader
            result["hits"] = [
                {
                    "id": c.source.id,
                    "score": score,
                    "plan": c.plan,
                    "matched": sorted(c.keys & keys),
                }
                for c, score in hits
            ]
            result["citation"] = self._inspect(result["source"]) if result["source"] else None
            return result

    def audit(self):
        """Recompute each visible card against its live ancestor closure and original bytes."""
        with self._tx():
            if self.db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("broken reference")
            cards = self._cards()
            m = self._manager()
            seen, prefix = set(), []
            for card in cards:
                uid = card.source.id
                row = self._inspect(uid)
                raw = self._row(uid)["body"]
                if raw is not None:
                    text, loc = decode(row["kind"], raw, row["media"], row["title"])
                    if text != row["text"] or loc != row["locator"]:
                        raise ValueError("evidence drift")
                if not set(row["parents"]) <= seen:
                    raise ValueError("unavailable parent")
                if (
                    card
                    != m.write([card.source], [c for c in prefix if c.source.at < card.source.at])[
                        0
                    ]
                ):
                    raise ValueError("index drift")
                seen.add(uid)
                prefix.append(card)
            if self.db.execute(
                """SELECT 1 FROM sources s JOIN retired r
                   ON s.space=r.space AND (s.sha=r.sha OR s.id=r.id) WHERE s.space=?""",
                (self.space,),
            ).fetchone():
                raise ValueError("withdrawn source present")
            return {
                "live": len(cards),
                "valid": True,
                "revision": self._state()[1],
                "retired": self.db.execute(
                    "SELECT COUNT(*) FROM retired WHERE space=?", (self.space,)
                ).fetchone()[0],
            }

    def storage(self):
        with self._tx():
            row = self.db.execute(
                """SELECT COUNT(*) AS sources,COALESCE(SUM(length(body)),0)
                AS raw_bytes,COALESCE(SUM(length(CAST(evidence AS blob))+length(CAST(title AS blob))
                +length(CAST(locator AS blob))),0) AS evidence_bytes
                FROM sources WHERE space=?""",
                (self.space,),
            ).fetchone()
            keys = self.db.execute(
                """SELECT COUNT(*) AS postings,COALESCE(SUM(
                length(CAST(term AS blob))+length(p.id)),0) AS posting_payload_bytes
                FROM postings p JOIN sources s ON p.id=s.id WHERE space=?""",
                (self.space,),
            ).fetchone()
            model_bytes = self.db.execute(
                """SELECT SUM(length(weights)) FROM models
                WHERE hash IN (SELECT model FROM revisions WHERE space=?)""",
                (self.space,),
            ).fetchone()[0]
            return {
                **dict(row),
                **dict(keys),
                "model_bytes": model_bytes,
                "database_bytes": self.db.execute("PRAGMA page_count").fetchone()[0]
                * self.db.execute("PRAGMA page_size").fetchone()[0],
            }
