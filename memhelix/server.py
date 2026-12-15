"""A loopback JSON interface to a single local Memory. No remote services or plug-ins."""

from __future__ import annotations

import base64
import binascii
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .policy import MODEL_DIR, Manager
from .store import Memory


def call(store: Memory, operation, args):
    if not isinstance(args, dict):
        raise ValueError("expected a JSON object")
    params = dict(args)
    if operation in {"put", "correct", "verify"} and "body_b64" in params:
        if "body" in params:
            raise ValueError("supply only one body")
        params["body"] = base64.b64decode(params.pop("body_b64"), validate=True)
    if operation == "verify" and isinstance(params.get("body"), str):
        params["body"] = params["body"].encode()
    if operation == "put_session":
        for entry in params["entries"]:
            if "body_b64" in entry:
                if "body" in entry:
                    raise ValueError("supply only one body")
                entry["body"] = base64.b64decode(entry.pop("body_b64"), validate=True)
    if operation == "migrate":
        name = params.pop("manager", "manager")
        if name not in {"manager", "starter"}:
            raise ValueError("expected a packaged manager")
        return store.migrate(Manager.load(MODEL_DIR / f"{name}.json"), **params)
    methods = {
        "advance": store.advance,
        "put_session": store.put_session,
        "ask": store.ask,
        "inspect": store.inspect,
        "revisions": store.revisions,
        "list": store.list,
        "storage": store.storage,
        "audit": store.audit,
        "put": store.put,
        "correct": store.correct,
        "delete": store.delete,
        "expire": store.expire,
        "rollback": store.rollback,
        "verify": store.verify,
    }
    if operation not in methods:
        raise KeyError("unknown operation")
    return methods[operation](**params)


def handler(store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, data, mime="application/json"):
            if mime == "application/json":
                data = json.dumps(data, ensure_ascii=True, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; "
                "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; object-src 'none'; base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def valid_origin(self):
            host = self.headers.get("Host")
            return host in {
                f"{n}:{self.server.server_port}" for n in ("127.0.0.1", "localhost")
            } and (self.headers.get("Origin") in (None, "http://" + host))

        def do_GET(self):
            if not self.valid_origin():
                self.send(403, {"error": "local access only"})
            elif self.path == "/":
                self.send(
                    200,
                    Path(__file__).with_name("inspector.html").read_bytes(),
                    "text/html; charset=utf-8",
                )
            elif self.path == "/health":
                self.send(200, {"ok": True})
            else:
                self.send(404, {"error": "unknown endpoint"})

        def do_POST(self):
            if not self.valid_origin():
                return self.send(403, {"error": "local access only"})
            if not self.path.startswith("/v1/"):
                return self.send(404, {"error": "unknown endpoint"})
            if self.headers.get_content_type() != "application/json":
                return self.send(415, {"error": "requires application/json"})
            try:
                size = int(self.headers.get("Content-Length", -1))
                if not 0 < size <= 12 * 1024 * 1024:
                    return self.send(413, {"error": "invalid length"})
                args = json.loads(self.rfile.read(size))
                result = call(store, self.path[4:], args)
            except KeyError:
                return self.send(404, {"error": "operation, revision or live source missing"})
            except (TypeError, ValueError, binascii.Error, OverflowError):
                return self.send(400, {"error": "invalid input or state transition"})
            except Exception:
                return self.send(500, {"error": "storage or decoding error"})
            self.send(200, {"result": result})

    return Handler


def serve(store, port=8765):
    return ThreadingHTTPServer(("127.0.0.1", port), handler(store))


def stdio(store, input_stream, output_stream):
    """One method and arguments per line. A failed operation cannot poison the next."""
    for line in input_stream:
        try:
            request = json.loads(line)
            result = call(store, request["operation"], request.get("args", {}))
            answer = {"result": result}
        except (ValueError, KeyError, TypeError, AttributeError):
            answer = {"error": "invalid operation, input, or state"}
        except Exception:
            answer = {"error": "storage or decoding error"}
        print(json.dumps(answer, allow_nan=False), file=output_stream, flush=True)


class Client:
    def __init__(self, port=8765):
        self.url = f"http://127.0.0.1:{int(port)}/v1/"

    def request(self, operation, **args):
        if isinstance(args.get("body"), bytes):
            args["body_b64"] = base64.b64encode(args.pop("body")).decode()
        if operation == "put_session":
            entries = []
            for row in args["entries"]:
                entry = dict(row)
                if isinstance(entry.get("body"), bytes):
                    entry["body_b64"] = base64.b64encode(entry.pop("body")).decode()
                entries.append(entry)
            args["entries"] = entries
        req = Request(
            self.url + operation, json.dumps(args).encode(), {"Content-Type": "application/json"}
        )
        try:
            with urlopen(req, timeout=20) as response:
                return json.load(response)["result"]
        except HTTPError as error:
            with error:
                raise ValueError(json.load(error)["error"]) from error
