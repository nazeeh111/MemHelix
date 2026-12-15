"""One JSON request per line, over local stdin/stdout only."""

import argparse
import base64
import json
import sys

from .demo import demo
from .service import Manager

OPS = (
    "add",
    "withdraw",
    "correct",
    "issue",
    "deliver",
    "adjudicate",
    "correct_label",
    "seal",
    "rollback",
    "rebuild",
    "inspect",
    "answer",
    "original",
    "validate",
)


def execute(manager, request):
    if not isinstance(request, dict) or request.get("op") not in OPS:
        raise ValueError("unknown operation")
    args = request.copy()
    op = args.pop("op")
    if op in ("add", "correct"):
        if "body_b64" in args:
            if "body" in args:
                raise ValueError("supply a single source body")
            args["body"] = base64.b64decode(args.pop("body_b64"), validate=True)
        elif isinstance(args.get("body"), str):
            args["body"] = args["body"].encode()
    if op == "withdraw":
        if set(args) != {"ids"} or not isinstance(args["ids"], list):
            raise ValueError("expected a list of ids")
        return manager.withdraw(*args["ids"])
    if op == "original":
        return {"body_b64": base64.b64encode(manager.original(**args)).decode()}
    return getattr(manager, op)(**args)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["demo", "rpc", "inspect", "validate"])
    p.add_argument("--db", default=":memory:")
    p.add_argument("--step", action="store_true", help="pause between demo steps")
    args = p.parse_args()
    with Manager(args.db) as m:
        if args.command == "demo":
            for name, value in demo(m):
                print(name, flush=True)
                print(json.dumps(value, indent=2), flush=True)
                if args.step:
                    input("Continue with Enter ")
        elif args.command == "rpc":
            for line in sys.stdin:
                try:
                    response = {"ok": True, "result": execute(m, json.loads(line))}
                except (ValueError, KeyError, TypeError, OverflowError) as exc:
                    response = {"ok": False, "error": str(exc)}
                print(json.dumps(response), flush=True)
        else:
            print(json.dumps(execute(m, {"op": args.command}), indent=2))


if __name__ == "__main__":
    main()
