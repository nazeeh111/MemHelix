import json
import os
import threading
import unittest
from io import BytesIO, StringIO
from types import SimpleNamespace

from memhelix import Client, Memory
from memhelix.fixtures import document, swatch
from memhelix.receipts import handler, serve, stdio


class Wire:
    def __init__(self, request):
        self.request = BytesIO(request)
        self.response = BytesIO()

    def makefile(self, *args, **kwargs):
        return self.request

    def sendall(self, data):
        self.response.write(data)


class Service(unittest.TestCase):
    def setUp(self):
        self.store = Memory(":memory:")
        self.addCleanup(self.store.close)

    def dispatch(self, path, params=None, status=200):
        body = json.dumps(params).encode() if params is not None else b""
        method = "POST" if body else "GET"
        lines = [
            f"{method} {path} HTTP/1.1",
            "Host: 127.0.0.1:8765",
            "Content-Type: application/json",
            f"Content-Length: {len(body)}",
            "Connection: close",
            "",
            "",
        ]
        wire = Wire(b"\r\n".join(s.encode() for s in lines) + body)
        handler(self.store)(wire, ("127.0.0.1", 1234), SimpleNamespace(server_port=8765))
        header, data = wire.response.getvalue().split(b"\r\n\r\n", 1)
        self.assertEqual(int(header.split()[1]), status)
        self.assertIn(b"Cache-Control: no-store", header)
        if path == "/":
            return data
        value = json.loads(data)
        return value.get("result", value)

    def test_request_handler(self):
        self.assertIn(b"Revision inspector", self.dispatch("/"))
        self.assertTrue(self.dispatch("/health")["ok"])
        uid = self.dispatch("/v1/put", {"kind": "chat", "body": "Orchid meeting room = Indigo"})
        self.assertEqual(
            self.dispatch("/v1/ask", {"question": "Orchid meeting room?"})["source"], uid
        )
        self.dispatch("/v1/delete", {"uid": uid})
        self.dispatch("/v1/migrate", {"manager": "starter"})
        self.dispatch("/v1/rollback", {"revision": 1})
        self.assertEqual(self.dispatch("/v1/list", {}), [])
        self.assertIn("error", self.dispatch("/v1/inspect", {"uid": uid}, 404))
        self.assertIn("error", self.dispatch("/v1/put", {"kind": "unknown", "body": "x"}, 400))
        self.assertIn("error", self.dispatch("/v1/migrate", {"manager": "unknown"}, 400))

    def test_decisions_match_the_served_policy(self):
        current = self.dispatch("/v1/revisions", {})[-1]["model"]
        result = self.dispatch("/v1/trials", {})
        self.assertEqual(result["deployed"], current)
        self.assertEqual([r["accepted"] for r in result["trials"]], [True, False, False, False])
        self.assertIn("error", self.dispatch("/v1/trials", {"write": True}, 400))
        out = StringIO()
        stdio(self.store, [json.dumps({"operation": "trials"})], out)
        self.assertEqual(json.loads(out.getvalue())["result"], result)

    def test_task_route(self):
        task = self.dispatch("/v1/put", {"kind": "task", "body": "Aster courier = Bay"})
        self.assertEqual(self.dispatch("/v1/receipt", {"uid": task})["state"], "pending")
        uid = self.dispatch(
            "/v1/put", {"kind": "outcome", "body": "Assigned courier = Reed", "parents": [task]}
        )
        self.assertEqual(self.dispatch("/v1/receipt", {"uid": task})["source"], uid)
        self.dispatch("/v1/delete", {"uid": task})
        self.assertIn("error", self.dispatch("/v1/receipt", {"uid": task}, 404))

    def test_stream(self):
        lines = [
            "bad",
            json.dumps({"operation": "put", "args": {"kind": "chat", "body": "word"}}),
            json.dumps({"operation": "audit"}),
        ]
        out = StringIO()
        stdio(self.store, StringIO("\n".join(lines)), out)
        values = list(map(json.loads, out.getvalue().splitlines()))
        self.assertIn("error", values[0])
        self.assertEqual(values[2]["result"]["live"], 1)

    @unittest.skipUnless(os.getenv("MEMHELIX_TCP_TEST") == "1", "enable in network-capable CI")
    def test_live_http(self):
        with serve(self.store, 0) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                client = Client(server.server_port)
                job = client.request("put", kind="task", body="Deliver parcel")
                self.assertEqual(client.request("receipt", uid=job)["state"], "pending")
                client.request("delete", uid=job)
                image, pdf = client.request(
                    "put_session",
                    entries=[
                        dict(kind="image", body=swatch(), media="image/png", title="Orchid"),
                        dict(
                            kind="document",
                            body=document("Invoice code = Kilo"),
                            media="application/pdf",
                        ),
                    ],
                )
                self.assertEqual(
                    client.request("ask", question="Orchid image color?")["source"], image
                )
                self.assertEqual(
                    client.request("inspect", uid=pdf)["locator"]["method"], "pdf-text"
                )
                client.request("delete", uid=image)
                client.request("migrate", manager="starter", mode="rebuild")
                client.request("rollback", revision=1)
                with self.assertRaises(ValueError):
                    client.request("inspect", uid=image)
                self.assertEqual(client.request("audit")["live"], 1)
            finally:
                server.shutdown()
                thread.join(20)
