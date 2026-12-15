"""Explicit receipt lookup. There is no lexical fallback when a task has no live result."""

from __future__ import annotations

import json
from http.server import ThreadingHTTPServer

from . import server
from .store import Memory
from .trials import decisions


def receipt(store: Memory, uid: str):
    """An actionable receipt must have one unambiguous, strictly earlier task parent."""
    if not isinstance(uid, str):
        raise TypeError("expected a task ID")
    with store._tx():
        task = store._row(uid)
        if task["kind"] != "task":
            raise ValueError("only task IDs can be resolved")
        now, revision = store._state()
        linked = store.db.execute(
            """SELECT s.id,s.at,c.plan,
                      (SELECT count(*) FROM parents q JOIN sources t ON q.parent=t.id
                        WHERE q.child=s.id AND t.kind='task') AS tasks
               FROM parents p JOIN sources s ON p.child=s.id
               LEFT JOIN cards c ON c.id=s.id
               WHERE p.parent=? AND s.space=? AND s.kind='outcome' AND s.at<=?
               ORDER BY s.at,s.rowid""",
            (uid, store.space, now),
        ).fetchall()
        result = {
            "task": uid,
            "clock": now,
            "revision": revision,
            "state": "pending",
            "action": None,
            "answer": None,
            "citation": None,
            "source": None,
            "evidence": [r["id"] for r in linked],
        }
        if store._inspect(uid)["plan"] is None or any(r["plan"] is None for r in linked):
            result["state"] = "unavailable"
        elif len(linked) > 1 or any(r["tasks"] != 1 or r["at"] <= task["at"] for r in linked):
            # Shared outcomes remain inspectable, but do not assign a joint value to each job.
            result["state"] = "conflict"
        elif linked:
            info = store._inspect(linked[0]["id"])
            result.update(state="received", source=info["id"], citation=info, answer=info["text"])
            # Only a single explicit literal assignment licenses a suggested value.
            text = info["text"]
            if len(text.splitlines()) == 1 and text.count("=") == 1:
                key, value = (part.strip() for part in text.split("=", 1))
                if key and value:
                    result["action"] = {"operation": "select", "value": value}
        return result


def _status(store, operation, args):
    if not isinstance(args, dict):
        raise TypeError("expected a JSON object")
    if operation == "trials" and not args:
        return decisions()
    if operation == "receipt":
        return receipt(store, **args)
    raise ValueError("invalid status query")


def handler(store):
    """Expose read-only metadata and task status outside the frozen benchmark."""

    class TaskHandler(server.handler(store)):
        def do_POST(self):
            if self.path not in ("/v1/receipt", "/v1/trials"):
                return super().do_POST()
            if not self.valid_origin():
                return self.send(403, {"error": "local access only"})
            if self.headers.get_content_type() != "application/json":
                return self.send(415, {"error": "requires application/json"})
            try:
                size = int(self.headers.get("Content-Length", -1))
                if not 0 < size <= 4096:
                    return self.send(413, {"error": "invalid length"})
                data = json.loads(self.rfile.read(size))
                result = _status(store, self.path[4:], data)
            except KeyError:
                return self.send(404, {"error": "no live task"})
            except (ValueError, TypeError):
                return self.send(400, {"error": "invalid status query or evidence"})
            self.send(200, {"result": result})

    return TaskHandler


def serve(store, port=8765):
    return ThreadingHTTPServer(("127.0.0.1", port), handler(store))


def stdio(store, input_stream, output_stream):
    for line in input_stream:
        try:
            req = json.loads(line)
            if req["operation"] not in ("receipt", "trials"):
                server.stdio(store, [line], output_stream)
                continue
            value = {"result": _status(store, req["operation"], req.get("args", {}))}
        except (TypeError, KeyError, ValueError):
            value = {"error": "invalid request or no live task"}
        print(json.dumps(value, allow_nan=False), file=output_stream, flush=True)
