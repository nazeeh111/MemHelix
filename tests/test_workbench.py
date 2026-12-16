import io
import json
import os
import queue
import tempfile
import threading
import unittest
from html.parser import HTMLParser
from http.server import HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import urlopen

from memhelix.evolution import Manager, Rule
from memhelix.evolution.demo import demo
from memhelix.fixtures import document
from memhelix.workbench import STEPS, Client, Tour, endpoint, preview

from .test_api import Wire


class Structure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []
        self.tags = []
        self.choices = 0
        self.checked = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "a":
            self.links.append(a.get("href", ""))
        if tag == "input" and a.get("type") == "radio":
            self.choices += 1
            if "checked" in a:
                self.checked.append(a["id"])


class Workbench(unittest.TestCase):
    def request(self, handler, path, body=None, status=200, *, form=False):
        raw = (urlencode(body) if form else json.dumps(body)).encode() if body is not None else b""
        mime = "application/x-www-form-urlencoded" if form else "application/json"
        head = f"{'GET' if body is None else 'POST'} {path} HTTP/1.1\r\nHost: 127.0.0.1:8766\r\nContent-Type: {mime}\r\nContent-Length: {len(raw)}\r\nConnection: close\r\n\r\n"
        wire = Wire(head.encode() + raw)
        handler(wire, ("127.0.0.1", 1443), SimpleNamespace(server_port=8766))
        header, response = wire.response.getvalue().split(b"\r\n\r\n", 1)
        self.assertEqual(int(header.split()[1]), status, response[:150])
        if status != 303:
            self.assertIn(b"Cache-Control: no-store", header)
        return response.decode()

    def test_nine_step_walkthrough(self):
        with Manager() as m:
            t = Tour(m)
            web = endpoint(m, t)
            for i, (_, name, _, _) in enumerate(STEPS):
                if i > 0:
                    self.request(web, "/next", {"stage": i - 1}, 303, form=True)
                text = self.request(web, "/")
                self.assertIn(f"<h1>{name}</h1>", text)
                if i == 1:
                    self.assertIn("2 possible policies", text)
                    self.assertIn("hypothetical", text)
                    schedule = json.loads(
                        self.request(web, "/v2/schedule", dict(text="finish", scope="today"))
                    )["result"]
                    package = json.loads(
                        self.request(
                            web,
                            "/v2/questionnaire",
                            dict(text="finish", scope="today", uid=schedule["ask"]),
                        )
                    )["result"]
                    order = {"requests": [["finish", "today"], ["finish", "review"]]}
                    cost = json.loads(self.request(web, "/v2/queue_budget", order))["result"]
                    self.assertTrue(cost["exact"])
                    self.assertEqual((cost["fixed"], cost["degree"], cost["upper"]), (1, 1, 1))
                    self.assertEqual(cost["ask"], schedule["ask"])
                    for invalid in (None, "no", ["ab"], [["too", "many", "values"]], [[0, None]]):
                        self.request(web, "/v2/queue_budget", {"requests": invalid}, 400)
                    self.request(web, "/v2/queue_budget", {**order, "max_replies": 1}, 400)
                    self.assertEqual(package["fixed"], [schedule["ask"]])
                    worlds = package["hypothetical"]
                    self.assertNotEqual(worlds[0]["value"], worlds[1]["value"])
                    self.assertEqual(len(package["alternatives"]), 2)
                    self.assertTrue(schedule["exact"])
                    self.assertEqual(schedule["upper"], 1)
                    self.assertIn(schedule["ask"], text)
                    self.assertIn("Ask next", text)
                    self.request(web, "/next", {"stage": 0}, 409, form=True)
                if i == 2:
                    self.assertIn("<h2>paid</h2>", text)
                if i == 3:
                    self.assertIn("<h2>teal</h2>", text)
                if i == 7:
                    self.assertIn("<h2>orange</h2>", text)
                    self.assertNotIn("Accepted purple", text)
                if i == 8:
                    self.assertIn("<h2>lilac</h2>", text)
                    self.assertNotIn("Accepted blue", text)
            self.request(web, "/v2/withdraw", {"ids": ["fake"]}, 405)
            self.assertTrue(m.validate())

    def test_portable_example(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "tour.html"
            preview(dest)
            text = dest.read_text()
            structure = Structure()
            structure.feed(text)
            self.assertEqual(structure.choices, len(STEPS))
            self.assertEqual(structure.checked, ["s1"])
            self.assertNotIn("script", structure.tags)
            self.assertNotIn("form", structure.tags)
            self.assertIn("image/png;base64", text)
            self.assertEqual(len(set(structure.ids)), len(structure.ids))
            self.assertGreater(len(structure.links), 40)
            keys = set(structure.ids)
            self.assertTrue(all(k.startswith("#") and k[1:] in keys for k in structure.links))
            with self.assertRaises(FileExistsError):
                preview(dest)

    def test_edited_source_never_appears_in_rendered_view(self):
        with Manager() as m:
            web = endpoint(m)

            def post(op, **args):
                return json.loads(self.request(web, "/v2/" + op, args))["result"]

            uid = post("add", kind="chat", body="Blue <before>", value="Blue", scope="shade")
            before = self.request(web, "/inspect", {"text": "color", "scope": "shade"}, form=True)
            self.assertIn("&lt;before&gt;", before)
            self.assertIn("<h2>Blue</h2>", before)
            new = post(
                "correct", uid=uid, kind="chat", body="Green after", value="Green", scope="shade"
            )
            current = self.request(web, "/inspect", {"text": "color", "scope": "shade"}, form=True)
            self.assertNotIn("Blue", current)
            self.assertIn("<h2>Green</h2>", current)
            self.request(web, "/v2/inspect", {"uid": uid}, 404)
            post("withdraw", ids=[new])
            post("rebuild")
            post("rollback", cutoff=0)
            self.assertNotIn("Green", self.request(web, "/"))
            self.assertTrue(post("validate"))

    def test_literal_label_is_not_mistaken_for_a_residual_class(self):
        rule = Rule(((0, 0, 0, 0, 0, 0, 0, 1, 0),) * 8)
        with Manager(rule=rule) as m:
            for v in ("blue", "_other_"):
                m.add("chat", v.encode(), value=v, scope="item")
            fit = m.issue("status", scope="item", split="fit")
            m.deliver(fit["uid"], label="_other_")
            gate = m.issue("status", scope="item", split="gate")
            m.deliver(gate["uid"], success=False)
            m.seal()
            html = self.request(
                endpoint(m), "/inspect", dict(text="status", scope="item"), form=True
            )
            self.assertIn("resolves to _other_", html)
            self.assertEqual(html.count("resolves to another unlisted value"), 1)

    def test_dissent_is_not_described_as_support(self):
        with Manager(reader="plurality") as m:
            ids = [
                m.add("chat", f"Status {v}".encode(), value=v, scope="job")
                for v in ("blue", "blue", "green")
            ]
            web = endpoint(m)
            req = dict(text="status", scope="job")

            def votes():
                return json.loads(self.request(web, "/v2/trace", req))["result"]["programs"][0]

            before = votes()
            self.assertEqual(before["matching"], [ids[1], ids[0]])
            self.assertEqual(before["other_votes"], [ids[2]])
            self.assertEqual(before["value"], "blue")
            html = self.request(web, "/inspect", req, form=True)
            self.assertIn("Other votes", html)
            summary = html.split("Supporting records", 1)[1].split("</p>", 1)[0]
            self.assertNotIn(ids[2], summary)
            self.assertIn(ids[0], summary)
            m.withdraw(ids[1])
            m.rebuild()
            m.rollback(0)
            outcome = votes()
            self.assertEqual(outcome["value"], "green")
            self.assertEqual(outcome["matching"], [ids[2]])
            self.assertEqual(outcome["other_votes"], [ids[0]])
            self.assertNotIn(ids[1], self.request(web, "/inspect", req, form=True))

    def exercise_http_manager(self, client):
        self.assertEqual(client.inspect()["version"], 0)
        steps = []
        for step, result in demo(client):
            steps.append(step)
            if step == "Two possible histories":
                uid = result["audit"]["ask"]
                exact = client.questionnaire("finish", scope="today", uid=uid)
                self.assertEqual(exact["fixed"], [uid])
                self.assertEqual({x["value"] for x in exact["hypothetical"]}, {"lilac", "teal"})
                self.assertEqual(client.schedule("finish", scope="today")["upper"], 1)
                queue_price = client.queue_budget([("finish", "today"), ("finish", "review")])
                self.assertEqual(queue_price["ask"], uid)
                self.assertEqual(queue_price["upper"], 1)
                self.assertTrue(queue_price["exact"])
                for item in exact["hypothetical"]:
                    self.assertEqual(set(item["labels"]), {uid})
                    source = client.inspect(item["citation"])
                    self.assertEqual(source["data"]["evidence"]["value"], item["value"])
        self.assertEqual(steps[-1], "Verified against a fresh reconstruction")
        self.assertEqual(client.answer("finish", scope="tomorrow")["value"], "orange")
        self.assertEqual(client.answer("finish", scope="today")["value"], "lilac")
        final = client.queue_budget([("finish", "tomorrow"), ("finish", "today")])
        self.assertIsNone(final["ask"])
        self.assertEqual((final["lower"], final["upper"]), (0, 0))
        trace_response = client.trace("finish", scope="tomorrow")
        self.assertEqual({r["value"] for r in trace_response["programs"]}, {"orange"})
        self.assertTrue(client.validate())

    def test_client_full_migration_with_byte_transport(self):
        with Manager() as m:
            web = endpoint(m)

            def transport(req, timeout):
                self.assertEqual(req.get_method(), "POST")
                self.assertEqual(req.headers["Content-type"], "application/json")
                response = self.request(web, req.selector, json.loads(req.data))
                return io.BytesIO(response.encode())

            with patch("memhelix.workbench.urlopen", transport):
                self.exercise_http_manager(Client())

    @unittest.skipUnless(os.getenv("MEMHELIX_TCP_TEST") == "1", "enable in network-capable CI")
    def test_real_http(self):
        ready = queue.Queue()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "lifecycle.sqlite"

        def run():
            try:
                with Manager(path) as m, HTTPServer(("127.0.0.1", 0), endpoint(m)) as server:
                    ready.put(server)
                    server.serve_forever(poll_interval=0.05)
            except OSError as err:
                ready.put(err)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        server = ready.get(timeout=10)
        if isinstance(server, OSError):
            raise server
        try:
            c = Client(server.server_port)
            self.exercise_http_manager(c)
            source = c.request(
                "add",
                kind="document",
                body=document("Status green"),
                value="green",
                media_type="application/pdf",
                scope="x",
            )
            self.assertEqual(c.request("answer", text="status", scope="x")["value"], "green")
            with urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=5) as response:
                self.assertIn(source.encode(), response.read())
            c.request("withdraw", ids=[source])
            self.assertEqual(c.request("answer", text="status", scope="x")["status"], "decline")
            self.assertTrue(c.request("validate"))
        finally:
            server.shutdown()
            thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        with Manager(path) as reopened:
            self.assertNotIn(source, reopened.inspect()["inputs"])
            self.assertEqual(reopened.answer("finish", scope="tomorrow")["value"], "orange")
            self.assertTrue(reopened.validate())
