"""Single-workspace, transactional manager. Only current inputs persist.

A rollback changes a learning cutoff. It never replaces the live source set,
restores historical answers or writes discarded labels back into the store.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import asdict

from ..media import checksum, decode
from .audit import plan
from .coupling import Dependence
from .gates import Rule
from .index import PROGRAMS, Evidence, Question
from .repair import Ledger, Lesson
from .serving import Serving
from .weights import supervised


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def field(text, *, blank=False):
    if (
        not isinstance(text, str)
        or "\0" in text
        or len(text) > 8192
        or (not text.strip() and not (blank and text == ""))
    ):
        raise ValueError("expected a nonempty string up to 8192 characters")
    return text


def lesson(payload):
    d = payload.copy()
    d["parents"] = tuple(d["parents"])
    d["question"] = Question(**d["question"])
    return Lesson(**d)


class Manager:
    """Use one instance per thread. Concurrent handles refresh at transaction boundaries."""

    def __init__(self, path=":memory:", *, rule=None, reader=None, epochs=None):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.execute("PRAGMA secure_delete=ON")
        self._version = -1
        try:
            self.db.execute("BEGIN IMMEDIATE")
            names = {
                r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if not names:
                options = dict(
                    format=1,
                    programs=PROGRAMS,
                    rule=asdict(rule or supervised()),
                    reader=reader or "first",
                    epochs=16 if epochs is None else epochs,
                )
                self.db.execute(
                    "CREATE TABLE mh_header(version INTEGER,sealed INTEGER,"
                    "cutoff INTEGER,config TEXT)"
                )
                self.db.execute("INSERT INTO mh_header VALUES(0,0,0,?)", (encode(options),))
                self.db.execute(
                    "CREATE TABLE mh_record(uid TEXT PRIMARY KEY,kind TEXT,payload TEXT,body BLOB)"
                )
                self.db.execute("CREATE TABLE mh_retired(uid TEXT PRIMARY KEY)")
            elif names != {"mh_header", "mh_record", "mh_retired"}:
                raise ValueError("use a separate database for the adaptive manager")
            self._sync()
            if (
                (rule is not None and self._log.table.rule != rule)
                or (epochs is not None and len(self._log.table.counts) != epochs)
                or (reader is not None and self._log.reader != reader)
            ):
                raise ValueError("the database configuration is immutable")
            self.db.commit()
        except BaseException:
            self.db.rollback()
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self.db.close()
        self._log = self._serve = None
        self._pending = {}

    def _sync(self):
        rows = self.db.execute("SELECT * FROM mh_header").fetchall()
        if len(rows) != 1:
            raise ValueError("invalid workspace")
        v, sealed, cutoff, text = rows[0]
        if v == self._version:
            return
        d = json.loads(text)
        if (
            d["format"] != 1
            or tuple(d["programs"]) != PROGRAMS
            or type(d["epochs"]) is not int
            or not 1 <= d["epochs"] <= 256
            or not 0 <= cutoff <= sealed <= d["epochs"]
        ):
            raise ValueError("unsupported workspace configuration")
        d["rule"]["prior"] = tuple(tuple(row) for row in d["rule"]["prior"])
        log = Ledger([], Rule(**d["rule"]), d["epochs"], d["reader"])
        pending = {}
        items = []
        for uid, kind, data in self.db.execute(
            "SELECT uid,kind,payload FROM mh_record ORDER BY rowid"
        ):
            obj = json.loads(data)
            if kind == "source":
                source = obj["evidence"]
                source["parents"] = tuple(source["parents"])
                if source["uid"] != uid:
                    raise ValueError("inconsistent source identifier")
                log.index.add(Evidence(**source))
            elif kind == "pending":
                pending[uid] = obj
            elif kind == "lesson":
                if obj["question"]["uid"] != uid:
                    raise ValueError("inconsistent judgment identifier")
                items.append(lesson(obj))
            else:
                raise ValueError("unknown record kind")
        for item in items:
            log.add(item)
        self._serve = Serving(log, log.table.solve(cutoff))
        self._log, self._pending = log, pending
        self._sealed, self._cutoff = sealed, cutoff
        self._version = v

    @contextmanager
    def _transaction(self, write=False):
        self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            self._sync()
            yield
            if write:
                self.db.execute(
                    "UPDATE mh_header SET version=version+1,sealed=?,cutoff=?",
                    (self._sealed, self._cutoff),
                )
            self.db.commit()
            if write:
                self._version += 1
        except BaseException:
            self.db.rollback()
            self._version = -1
            self._log = self._serve = None
            self._pending = {}
            raise

    def _id(self):
        while True:
            uid = uuid.uuid4().hex
            if not self.db.execute("SELECT 1 FROM mh_retired WHERE uid=?", (uid,)).fetchone():
                return uid

    def _put(self, uid, kind, data, body=None, *, update=False):
        record = (kind, encode(data), body, uid)
        if update:
            if (
                self.db.execute(
                    "UPDATE mh_record SET kind=?,payload=?,body=? WHERE uid=?", record
                ).rowcount
                != 1
            ):
                raise KeyError(uid)
        else:
            self.db.execute("INSERT INTO mh_record(kind,payload,body,uid) VALUES(?,?,?,?)", record)

    def _remove(self, uids):
        for uid in sorted(uids):
            if self.db.execute("DELETE FROM mh_record WHERE uid=?", (uid,)).rowcount != 1:
                raise KeyError(uid)
            self.db.execute("INSERT INTO mh_retired VALUES(?)", (uid,))

    def _parents(self, ids):
        if not isinstance(ids, (tuple, list)):
            raise ValueError("parents must be a list of live evidence IDs")
        keys = tuple(dict.fromkeys(ids))
        if set(keys) - self._log.index.sources.keys():
            raise ValueError("unknown or withdrawn dependency")
        return keys

    def _compile(self, *, rebuild=False):
        if rebuild:
            self._log = self._log.full()
        reach = self._log.table.solve(self._cutoff)
        self._serve = Serving(self._log, reach, None if rebuild else self._serve)
        return asdict(self._serve.migration)

    def _insert(
        self,
        kind,
        body,
        *,
        value=None,
        media_type="text/plain",
        title="",
        role=None,
        scope="",
        parents=(),
    ):
        if kind not in ("chat", "document", "image", "outcome"):
            raise ValueError("unknown source kind")
        if kind == "outcome" and (not parents or role not in (None, "result")):
            raise ValueError("a result requires its originating evidence")
        if kind != "outcome" and role == "result":
            raise ValueError("only outcomes can be result evidence")
        text, locator = decode(kind, body, media_type, title)
        if kind == "image":
            color = text.rsplit(" = ", 1)[-1]
            if value is not None and value != color:
                raise ValueError("image value must match the measured color")
            value = color
        field(value)
        if value not in text:
            raise ValueError("the value must be a literal span of the source")
        start = text.rindex(value) if kind == "image" else text.index(value)
        role = (
            role
            or {"chat": "user", "document": "offer", "image": "offer", "outcome": "result"}[kind]
        )
        uid = self._id()
        source = Evidence(
            uid,
            self._version + 1,
            text,
            value,
            field(scope, blank=True),
            role,
            self._parents(parents),
        )
        self._log.index.add(source)
        self._put(
            uid,
            "source",
            dict(
                evidence=asdict(source),
                media_type=media_type,
                kind=kind,
                digest=checksum(body),
                locator=locator,
                title=title,
                span=[start, start + len(value)],
            ),
            body,
        )
        return uid

    def add(self, kind, body, **options):
        with self._transaction(True):
            uid = self._insert(kind, body, **options)
            self._compile()
            return uid

    def _withdraw(self, ids):
        keys = set(ids)
        if not keys:
            raise ValueError("specify a live record")
        sources = self._log.index.sources.keys() & keys
        lessons = self._log.lessons.keys() & keys
        pending = self._pending.keys() & keys
        if keys - (sources | lessons | pending):
            raise KeyError("unknown or already retired record")
        original = set(self._log.index.sources) | set(self._log.lessons)
        work = self._log.retract(sources, lessons)
        removed = original - self._log.index.sources.keys() - self._log.lessons.keys()
        pending.update(
            k
            for k, p in self._pending.items()
            if removed.intersection(p["parents"] + p["support"])
        )
        self._remove(removed | pending)
        for k in pending:
            del self._pending[k]
        return dict(work=asdict(work), pending=len(pending), retired=len(removed | pending))

    def withdraw(self, *uids):
        with self._transaction(True):
            result = self._withdraw(uids)
            result["migration"] = self._compile()
            return result

    def correct(self, uid, kind, body, **options):
        """Atomically retire a source and all declared descendants, then insert at now."""
        with self._transaction(True):
            if uid not in self._log.index.sources:
                raise KeyError(uid)
            self._withdraw([uid])
            new = self._insert(kind, body, **options)
            self._compile()
            return new

    def _question(self, text, scope, uid=""):
        return Question(uid, self._version + 1, field(text), field(scope, blank=True))

    def answer(self, text, *, scope="", explain=False):
        with self._transaction():
            q = self._question(text, scope)
            result = self._serve.certify(q)
            reach = self._serve.reach
            result.update(version=self._version, cutoff=self._cutoff, policies=len(reach.final))
            if explain:
                obs = self._serve.observe(q)
                result["programs"] = {
                    PROGRAMS[k]: list(obs.hits[k]) for k in self._serve.arms[bool(scope)]
                }
                if result["status"] == "ambiguous":
                    target = (obs,)
                    choice = plan(self._log.table, cutoff=self._cutoff, target=target)
                    proof = Dependence(self._log.table, reach, target)
                    result["audit"] = asdict(choice)
                    result["fixed_questionnaire"] = sorted(proof.fixed)
                    witnesses = []
                    for p, world in proof.witness(choice.ask):
                        value, cite = obs.read(p)
                        hypothetical = {
                            k: y for k, y in world.items() if self._log.lessons[k].known is None
                        }
                        witnesses.append(
                            dict(
                                policy=p,
                                answer=value,
                                citation=cite,
                                hypothetical_labels=hypothetical,
                            )
                        )
                    result["witnesses"] = witnesses
            return result

    def _open(self):
        if self._cutoff != self._sealed:
            raise ValueError("restore the latest round before continuing training")
        if self._sealed >= len(self._log.table.counts):
            raise ValueError("configured round limit reached")

    def issue(self, text, *, split, scope="", parents=()):
        with self._transaction(True):
            self._open()
            if split not in ("fit", "gate"):
                raise ValueError("choose fit or gate before the outcome")
            uid = self._id()
            q = self._question(text, scope, uid)
            result = self._serve.certify(q)
            support = sorted({k for o in result["options"] for k in o["sources"]})
            pending = dict(
                question=asdict(q),
                split=split,
                logged=result["value"],
                parents=list(self._parents(parents)),
                support=support,
            )
            self._put(uid, "pending", pending)
            self._pending[uid] = pending
            return dict(uid=uid, decision=result)

    def deliver(self, uid, *, label=None, success=None, parents=()):
        """Register external truth OR a single bit for the action actually issued."""
        with self._transaction(True):
            self._open()
            pending = self._pending[uid]
            if (label is None) == (success is None):
                raise ValueError("supply either an independent label or a success bit")
            lineage = list(pending["parents"]) + list(self._parents(parents))
            excluded = None
            if success is not None:
                if type(success) is not bool or pending["logged"] is None:
                    raise ValueError("a binary outcome needs one observed action")
                if pending["split"] == "fit":
                    raise ValueError("use independently labeled fit examples")
                lineage += pending["support"]
                if success:
                    label = pending["logged"]
                else:
                    excluded = pending["logged"]
            else:
                field(label, blank=True)
            v = Lesson(
                Question(**pending["question"]),
                self._sealed,
                pending["split"],
                self._version + 1,
                label,
                excluded,
                self._parents(lineage),
            )
            self._log.add(v)
            self._put(uid, "lesson", asdict(v), update=True)
            del self._pending[uid]
            return dict(epoch=v.epoch, delivered=v.delivered)

    def adjudicate(self, uid, label, *, parents=()):
        """Resolve an unknown outcome in its original comparison using information available now."""
        with self._transaction(True):
            if self._log.lessons[uid].known is not None:
                raise ValueError("a known label needs a correction instead")
            self._log.revise_label(
                uid, field(label, blank=True), at=self._version + 1, parents=self._parents(parents)
            )
            self._put(uid, "lesson", asdict(self._log.lessons[uid]), update=True)
            return self._compile()

    def correct_label(self, uid, label, *, parents=()):
        with self._transaction(True):
            self._open()
            old = self._log.lessons[uid]
            self._withdraw([uid])
            new = self._id()
            q = Question(new, old.question.at, old.question.text, old.question.scope)
            v = Lesson(
                q,
                self._sealed,
                old.split,
                self._version + 1,
                field(label, blank=True),
                parents=self._parents(list(old.parents) + list(self._parents(parents))),
            )
            self._log.add(v)
            self._put(new, "lesson", asdict(v))
            self._compile()
            return new

    def seal(self):
        """Advance on delivered lessons only. Outstanding requests can arrive in later rounds."""
        with self._transaction(True):
            self._open()
            if min(self._log.table.counts[self._sealed]) < 1:
                raise ValueError("a round requires independent fit and gate examples")
            self._sealed += 1
            self._cutoff = self._sealed
            return self._compile()

    def rollback(self, cutoff):
        with self._transaction(True):
            if type(cutoff) is not int or not 0 <= cutoff <= self._sealed:
                raise ValueError("invalid number of rounds")
            self._cutoff = cutoff
            return self._compile()

    def rebuild(self):
        with self._transaction(True):
            return self._compile(rebuild=True)

    def inspect(self, uid=None):
        with self._transaction():
            if uid is None:
                reach = self._serve.reach
                return dict(
                    version=self._version,
                    rounds=self._sealed,
                    cutoff=self._cutoff,
                    inputs=list(self._log.index.sources),
                    pending=list(self._pending),
                    lessons=list(self._log.lessons),
                    programs=PROGRAMS,
                    reach=asdict(reach),
                    proposals=[[e.result for e in layer] for layer in reach.layers],
                    migration=asdict(self._serve.migration),
                    retired=self.db.execute("SELECT count(*) FROM mh_retired").fetchone()[0],
                )
            row = self.db.execute(
                "SELECT kind,payload FROM mh_record WHERE uid=?", (uid,)
            ).fetchone()
            if row is None:
                raise KeyError("no live record")
            data = {"type": row[0], "data": json.loads(row[1])}
            if row[0] == "lesson":
                data["current"] = asdict(self._log.observations[uid])
            if row[0] == "source":
                data["witnesses"] = sorted(self._log.reverse.get(uid, ()))
                data["dependent_lessons"] = sorted(self._log.dependencies.get(uid, ()))
                data["children"] = sorted(self._log.index.children.get(uid, ()))
            return data

    def original(self, uid):
        with self._transaction():
            row = self.db.execute(
                "SELECT body,payload FROM mh_record WHERE uid=? AND kind='source'", (uid,)
            ).fetchone()
            if row is None:
                raise KeyError("no live source")
            if checksum(row[0]) != json.loads(row[1])["digest"]:
                raise ValueError("source checksum mismatch")
            return row[0]

    def validate(self):
        with self._transaction():
            self._log.validate()
            rebuilt = Serving(self._log, self._log.table.solve(self._cutoff))
            if (
                rebuilt.reach != self._serve.reach
                or self._serve.index.data != rebuilt.index.data
                or self._serve.index.scopes != rebuilt.index.scopes
            ):
                raise ValueError("invalid deployment")
            if self.db.execute("SELECT 1 FROM mh_record JOIN mh_retired USING(uid)").fetchone():
                raise ValueError("retired record is still live")
            for uid, data, body in self.db.execute(
                "SELECT uid,payload,body FROM mh_record WHERE kind='source'"
            ):
                obj = json.loads(data)
                text, loc = decode(obj["kind"], body, obj["media_type"], obj["title"])
                start, end = obj["span"]
                item = self._log.index.sources[uid]
                if (
                    text != item.text
                    or loc != obj["locator"]
                    or text[start:end] != item.value
                    or checksum(body) != obj["digest"]
                ):
                    raise ValueError("source differs from extraction")
            return True
