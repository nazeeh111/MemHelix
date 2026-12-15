"""Run a local service, inspect a source or replay the end-to-end demonstration."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .fixtures import document, swatch
from .policy import MODEL_DIR, Manager
from .receipts import receipt, serve, stdio
from .store import Memory


def demo(path=":memory:"):
    if str(path) != ":memory:" and Path(path).exists():
        raise ValueError("demo needs a new database path")
    starter, final = Manager.load(MODEL_DIR / "starter.json"), Manager.load()
    with Memory(path, manager=starter) as store:
        chat = json.dumps([{"role": "user", "content": "Orchid meeting room = Lakeview"}])
        meeting, image, invoice = store.put_session(
            [
                dict(kind="chat", body=chat, media="application/json", title="Orchid meeting"),
                dict(kind="image", body=swatch(), media="image/png", title="Orchid"),
                dict(
                    kind="document",
                    body=document("Orchid invoice code = Cobalt-73"),
                    media="application/pdf",
                    title="Orchid invoice",
                ),
            ]
        )
        store.put("chat", "Orchid rehearsal = Tuesday", title="Rehearsal")
        job = store.put("task", "Orchid courier request = Wren", title="Courier request")
        obsolete = store.put("chat", "Withdrawn booking = lodestar")
        derived = store.put("document", "Dispatch summary = ghostword", parents=[obsolete])
        before = store.ask("Orchid meeting room?")
        earlier = receipt(store, job)
        migration = store.migrate(final, expected=1)
        # A result is available only on receipt, not when its task was issued.
        received_id = store.put(
            "outcome",
            "Orchid courier confirmed outcome = North-19",
            parents=[job],
            title="Delivery confirmation",
        )
        meeting = store.correct(
            meeting, json.dumps([{"role": "user", "content": "Orchid meeting room = Indigo"}])
        )
        removed = store.delete(obsolete)
        # Include the receipt in a second migration, then roll past the correction.
        rebuilt = store.migrate(final, mode="rebuild", expected=2)
        rollback = store.rollback(1, expected=3)
        checks = []
        for word in ("lodestar", "ghostword", "Lakeview"):
            if store.ask(word)["evidence"]:
                raise RuntimeError("withdrawn evidence returned")
            checks.append(word)
        for uid in (obsolete, derived):
            try:
                store.inspect(uid)
            except KeyError:
                continue
            raise RuntimeError("deleted source resolvable")
        live = store.migrate(final, expected=4)
        results = []
        for question, uid, answer in (
            ("Orchid meeting room?", meeting, "Indigo"),
            ("Orchid image color?", image, "teal"),
            ("Orchid invoice code?", invoice, "Cobalt-73"),
            ("Orchid courier request?", job, "Wren"),
            ("Orchid courier outcome?", received_id, "North-19"),
        ):
            result = store.ask(question, action=uid == received_id)
            if result["source"] != uid or result["answer"] != answer:
                raise RuntimeError(
                    f"unexpected source or answer for {question}: {result['answer']}"
                )
            results.append(
                {k: result[k] for k in ("answer", "action", "source")}
                | {"question": question, "sha256": result["citation"]["sha256"]}
            )
        if earlier["state"] != "pending" or receipt(store, job)["source"] != received_id:
            raise RuntimeError("task result is not linked to its receipt")
        if earlier["answer"] is not None or set(removed) != {obsolete, derived}:
            raise RuntimeError("availability or lineage violation")
        return {
            "initial_room": before["answer"],
            "outcome_before_receipt": earlier["answer"],
            "migrations": [migration, rebuilt, rollback, live],
            "answers": results,
            "absent_after_rollback": len(checks),
            "audit": store.audit(),
        }


def main():
    parser = argparse.ArgumentParser(prog="memhelix", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="replay generated inputs").add_argument("--db", default=":memory:")
    sub.add_parser("preview", help="save an offline walkthrough of the demo").add_argument("path")
    trials = sub.add_parser("trials", help="inspect packaged training decisions")
    trials.add_argument("--round", type=int, choices=range(1, 5))
    trials.add_argument("--json", action="store_true")
    for name in ("serve", "stdio", "inspect", "audit", "revisions", "ask", "install", "rollback"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--db", required=True)
        cmd.add_argument("--space", default="default")
        if name == "serve":
            cmd.add_argument("--port", type=int, default=8765)
        elif name == "inspect":
            cmd.add_argument("id", nargs="?")
        elif name == "ask":
            cmd.add_argument("question")
            cmd.add_argument("--reader", default="linear", choices=["linear", "quadratic"])
        elif name == "install":
            cmd.add_argument("model", type=Path)
            cmd.add_argument("--mode", choices=["selective", "rebuild"], default="selective")
        elif name == "rollback":
            cmd.add_argument("revision", type=int)
    task = sub.add_parser("receipt", help="check a specific task without guessing")
    task.add_argument("--db", required=True)
    task.add_argument("--space", default="default")
    task.add_argument("id")
    args = parser.parse_args()
    if args.command == "trials":
        from .trials import decisions, describe

        value = decisions()
        if args.round:
            value = value["trials"][args.round - 1]
        elif not args.json:
            print(describe(value))
            return
    elif args.command == "preview":
        from .preview import walkthrough

        value = walkthrough(args.path)
    elif args.command == "demo":
        value = demo(args.db)
    else:
        if args.command not in ("serve", "stdio") and not Path(args.db).is_file():
            parser.error("database does not exist")
        with Memory(args.db, args.space) as store:
            if args.command == "stdio":
                return stdio(store, sys.stdin, sys.stdout)
            if args.command == "serve":
                with serve(store, args.port) as server:
                    print(f"Inspector at http://127.0.0.1:{server.server_port}/", flush=True)
                    try:
                        server.serve_forever()
                    except KeyboardInterrupt:
                        pass
                    return
            if args.command == "receipt":
                value = receipt(store, args.id)
            elif args.command == "install":
                value = store.migrate(Manager.load(args.model), mode=args.mode)
            elif args.command == "rollback":
                value = store.rollback(args.revision)
            elif args.command == "inspect":
                value = store.inspect(args.id) if args.id else store.list()
            elif args.command == "ask":
                value = store.ask(args.question, reader=args.reader)
            elif args.command == "audit":
                value = store.audit()
            else:
                value = store.revisions()
    print(json.dumps(value, indent=2))


if __name__ == "__main__":
    main()
