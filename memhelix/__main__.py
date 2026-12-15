"""Run a local service, inspect a source or replay the end-to-end demonstration."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .demo import demo
from .policy import Manager
from .receipts import receipt, serve, stdio
from .store import Memory


def main():
    parser = argparse.ArgumentParser(prog="memhelix", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    replay = sub.add_parser("demo", help="replay generated inputs")
    replay.add_argument("--db", default=":memory:")
    replay.add_argument(
        "--live", action="store_true", help="use a temporary HTTP server and the SDK"
    )
    replay.add_argument(
        "--step", action="store_true", help="pause for inspection at each live stage"
    )
    sub.add_parser("preview", help="save an offline walkthrough of the demo").add_argument("path")
    trials = sub.add_parser("trials", help="inspect packaged training decisions")
    trials.add_argument("--round", type=int, choices=range(1, 5))
    trials.add_argument("--json", action="store_true")
    for name in (
        "serve",
        "stdio",
        "inspect",
        "verify",
        "audit",
        "revisions",
        "ask",
        "install",
        "rollback",
    ):
        cmd = sub.add_parser(name)
        cmd.add_argument("--db", required=True)
        cmd.add_argument("--space", default="default")
        if name == "serve":
            cmd.add_argument("--port", type=int, default=8765)
        elif name == "inspect":
            cmd.add_argument("id", nargs="?")
        elif name == "verify":
            cmd.add_argument("id")
            cmd.add_argument("original", type=Path)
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
        value = demo(args.db, live=args.live, step=args.step)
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
            elif args.command == "verify":
                from .media import MAX_BYTES

                try:
                    with args.original.open("rb") as src:
                        body = src.read(MAX_BYTES + 1)
                except OSError:
                    parser.error("cannot read comparison file")
                try:
                    ok = len(body) <= MAX_BYTES and store.verify(args.id, body)
                except KeyError:
                    ok = False
                print(json.dumps({"source": args.id, "verified": ok}))
                return 0 if ok else 1
            elif args.command == "ask":
                value = store.ask(args.question, reader=args.reader)
            elif args.command == "audit":
                value = store.audit()
            else:
                value = store.revisions()
    print(json.dumps(value, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
