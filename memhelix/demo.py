"""Use a fresh, generated store. The live variant goes through the public HTTP SDK."""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path
from urllib.error import HTTPError

from .fixtures import document, swatch
from .policy import MODEL_DIR, Manager
from .receipts import receipt, serve
from .server import Client, call
from .store import Memory


def scenario(request, checkpoint=None):
    """Run the same sequence through the local dispatcher or a live client."""

    def room(value):
        return json.dumps([{"role": "user", "content": "Orchid meeting room = " + value}])

    image_data, invoice_data = swatch(), document("Orchid invoice code = Cobalt-73")
    meeting, image, invoice = request(
        "put_session",
        entries=[
            dict(
                kind="chat",
                body=room("Lakeview"),
                media="application/json",
                title="Orchid meeting",
            ),
            dict(kind="image", body=image_data, media="image/png", title="Orchid"),
            dict(
                kind="document", body=invoice_data, media="application/pdf", title="Orchid invoice"
            ),
        ],
    )
    request("put", kind="chat", body="Orchid rehearsal = Tuesday", title="Rehearsal")
    job = request(
        "put", kind="task", body="Orchid courier request = Wren", title="Courier request"
    )
    obsolete = request("put", kind="chat", body="Withdrawn booking = lodestar")
    derived = request(
        "put", kind="document", body="Dispatch summary = ghostword", parents=[obsolete]
    )
    phases = []
    received_id = None
    retired = set()
    words = ("lodestar", "ghostword", "Lakeview")

    def phase(label):
        state = request("audit")
        current = request("ask", question="Orchid meeting room?")
        if current["source"] != meeting or current["answer"] != (
            "Indigo" if retired else "Lakeview"
        ):
            raise RuntimeError("unexpected room or citation")
        outcome = request("receipt", uid=job)
        if received_id is None:
            if outcome["state"] != "pending" or outcome["action"] is not None:
                raise RuntimeError("premature task decision")
        elif outcome["source"] != received_id or outcome["action"] != {
            "operation": "select",
            "value": "North-19",
        }:
            raise RuntimeError("missing receipt or invalid choice")
        if retired:
            if retired.intersection(row["id"] for row in request("list")):
                raise RuntimeError("withdrawn source visible")
            for word in words:
                if request("ask", question=word)["evidence"]:
                    raise RuntimeError("withdrawn term returned")
        for uid, data in ((image, image_data), (invoice, invoice_data)):
            if not request("verify", uid=uid, body=data):
                raise RuntimeError("media evidence changed")
        entry = {
            "phase": label,
            "revision": state["revision"],
            "live": state["live"],
            "retired": state["retired"],
            "room": current["answer"],
            "receipt": outcome["state"],
        }
        phases.append(entry)
        if checkpoint:
            checkpoint(entry)
        return outcome

    earlier = phase("Initial evidence")
    migration = request("migrate", manager="manager", expected=1)
    phase("Switched policy")
    received_id = request(
        "put",
        kind="outcome",
        body="Orchid courier confirmed outcome = North-19",
        parents=[job],
        title="Delivery confirmation",
    )
    phase("Receipt delivered")
    old = meeting
    meeting = request("correct", uid=old, body=room("Indigo"))
    removed = request("delete", uid=obsolete)
    if set(removed) != {obsolete, derived}:
        raise RuntimeError("incorrect dependency closure")
    retired.update([old, *removed])
    phase("Corrected room and withdrew booking")
    rebuilt = request("migrate", manager="manager", mode="rebuild", expected=2)
    phase("Rebuilt from originals")
    rollback = request("rollback", revision=1, expected=3)
    phase("Rolled back to the starter policy")
    for uid in retired:
        try:
            request("inspect", uid=uid)
        except KeyError:
            continue
        except ValueError as exc:
            if isinstance(exc.__cause__, HTTPError) and exc.__cause__.code == 404:
                continue
            raise
        raise RuntimeError("retired identifier still resolves")

    live = request("migrate", manager="manager", expected=4)
    phase("Reapplied the selected policy")
    results = []
    for question, uid, answer in (
        ("Orchid meeting room?", meeting, "Indigo"),
        ("Orchid image color?", image, "teal"),
        ("Orchid invoice code?", invoice, "Cobalt-73"),
        ("Orchid courier request?", job, "Wren"),
        ("Orchid courier outcome?", received_id, "North-19"),
    ):
        result = request("ask", question=question, action=uid == received_id)
        if result["source"] != uid or result["answer"] != answer:
            raise RuntimeError(f"unexpected source or answer for {question}: {result['answer']}")
        results.append(
            {k: result[k] for k in ("answer", "action", "source")}
            | {"question": question, "sha256": result["citation"]["sha256"]}
        )
    return {
        "initial_room": phases[0]["room"],
        "outcome_before_receipt": earlier["answer"],
        "phases": phases,
        "migrations": [migration, rebuilt, rollback, live],
        "answers": results,
        "absent_after_rollback": len(words),
        "audit": request("audit"),
    }


def demo(path=":memory:", *, live=False, step=False):
    if str(path) != ":memory:":
        try:
            Path(path).touch(mode=0o600, exist_ok=False)
        except FileExistsError as exc:
            raise ValueError("demo needs a new database path") from exc
    with Memory(path, manager=Manager.load(MODEL_DIR / "starter.json")) as store:
        if not (live or step):

            def dispatch(name, **args):
                return receipt(store, **args) if name == "receipt" else call(store, name, args)

            return scenario(dispatch)

        with serve(store, 0) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                print(
                    f"Inspector at http://127.0.0.1:{server.server_port}/",
                    file=sys.stderr,
                    flush=True,
                )

                def checkpoint(row):
                    print(
                        f"r{row['revision']} · {row['phase']} · {row['live']} sources · "
                        f"{row['room']} · receipt {row['receipt']}",
                        file=sys.stderr,
                        flush=True,
                    )
                    if step:
                        print(
                            "Refresh the inspector. Press Enter to continue.",
                            file=sys.stderr,
                            flush=True,
                        )
                        if not sys.stdin.readline():
                            raise EOFError(
                                "interactive demo needs a terminal or --live without --step"
                            )

                return scenario(Client(port=server.server_port).request, checkpoint)
            finally:
                server.shutdown()
                worker.join()
