"""Revision inspector for a live adaptive manager and a portable generated example."""

from __future__ import annotations

import argparse
import base64
import json
from collections import Counter
from dataclasses import asdict
from html import escape
from http.server import HTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from urllib.request import Request, urlopen

from .canonical import inspect_questions
from .evolution import Manager
from .evolution.__main__ import execute
from .evolution.demo import demo
from .evolution.index import PROGRAMS
from .server import handler
from .spectrum import queue_budget
from .strategy import advise

STEPS = (
    (1, "Draft", "today", "The current rule follows the customer's early color request."),
    (
        3,
        "Dispute",
        "today",
        "One evaluation order failed. The log says which color was wrong but leaves the right one open.",
    ),
    (
        4,
        "Agreement",
        "invoice",
        "The two possible rules agree about payment. No color judgment is needed here.",
    ),
    (
        5,
        "Judgment",
        "today",
        "An independent review confirms green on the evaluation order. The manager can now trust the printer's receipt on this order.",
    ),
    (
        6,
        "Waiting",
        "tomorrow",
        "The order has a conversation, swatch and quote. Its receipt has yet to arrive.",
    ),
    (7, "Delivery", "tomorrow", "The new receipt establishes the selected finish."),
    (
        8,
        "Correction",
        "tomorrow",
        "A new receipt replaces the old one. Its value is taken from a literal span.",
    ),
    (
        10,
        "Rollback",
        "tomorrow",
        "After a withdrawal, a rebuild and a rollback, the corrected result still stands.",
    ),
    (
        11,
        "Unlearn",
        "today",
        "A withdrawn training receipt takes its lesson with it. The remaining fit evidence cannot justify the earlier change.",
    ),
)
STATE_NAMES = (
    "Short intent, disagreement",
    "Long intent, disagreement",
    "Short intent, agreement",
    "Long intent, agreement",
    "Consistent, assertion or result",
    "Consistent, offer",
    "Conflicting, assertion or result",
    "Conflicting, offer",
)


def e(value):
    return escape(str(value), quote=True)


def label(value):
    return "Decline" if value == "" else e(value)


def uid_text(uid):
    return f'<code title="{e(uid)}">{e(uid[:8])}</code>'


def link(uid, prefix):
    return f'<a class="id" href="#{prefix}-{e(uid)}">{uid_text(uid)}</a>'


def sources(ids, prefix):
    return " ".join(link(k, prefix) for k in ids) if ids else '<span class="muted">None</span>'


def describe(info):
    data = info["data"]
    if info["type"] == "source":
        s = data["evidence"]
        return f"{e(s['scope'] or 'Open search')} &nbsp; / &nbsp; {e(data['kind'])} &nbsp; · &nbsp; {e(s['value'])}"
    return f"{e(data['question']['scope'])} &nbsp; / &nbsp; {e(data['split'])} &nbsp; · &nbsp; {e(data['question']['text'])}"


def artifact(m, uid, info, prefix, programs):
    d = info["data"]
    out = [
        f'<details class="item" id="{prefix}-{e(uid)}"><summary>{uid_text(uid)} <span>{describe(info)}</span></summary><div class="detail">'
    ]
    if info["type"] == "source":
        s = d["evidence"]
        start, end = d["span"]
        text = s["text"]
        raw = m.original(uid)
        out.append(
            f'<p class="quiet">Added at tick {s["at"]} · {e(s["role"])} · {len(raw):,} bytes</p>'
        )
        left, right = max(0, start - 200), min(len(text), end + 200)
        out.append(
            f"<blockquote>{'…' if left else ''}{e(text[left:start])}<mark>{e(text[start:end])}</mark>{e(text[end:right])}{'…' if right < len(text) else ''}</blockquote>"
        )
        if d["kind"] == "image" and len(raw) <= 128000:
            out.append(
                f'<img alt="Original palette sample" src="data:{e(d["media_type"])};base64,{base64.b64encode(raw).decode()}">'
            )
        out.append(
            f"<p>Parents &nbsp; {sources(s['parents'], prefix)}</p><p>Children &nbsp; {sources(info['children'], prefix)}</p>"
        )
        out.append(
            f"<p>Used in {len(info['witnesses'])} ranking lists. Dependent lessons &nbsp; {sources(info['dependent_lessons'], prefix)}</p>"
        )
        out.append(
            f'<p class="quiet">Checked original · SHA-256</p><code class="hash">{e(d["digest"])}</code>'
        )
        out.append(f"<pre>{e(json.dumps(d['locator'], indent=2))}</pre>")
    else:
        out.append(
            f"<p>Request at tick {d['question']['at']} · parents {sources(d['parents'], prefix)}</p>"
        )
        if info["type"] == "pending":
            out.append(f"<p>Waiting for feedback. Support {sources(d['support'], prefix)}</p>")
        else:
            verdict = (
                "Confirmed " + label(d["known"])
                if d["known"] is not None
                else "Excluded " + label(d["excluded"])
            )
            v = info["current"]
            out.append(
                f"<p>{verdict} · arrived at tick {d['delivered']} · round {d['epoch'] + 1}</p>"
            )
            out.append(
                '<div class="scroll"><table><thead><tr><th>Program</th><th>Choice</th><th>Evidence in order</th></tr></thead><tbody>'
            )
            for name, value, ids in zip(programs, v["choices"], v["hits"]):
                out.append(
                    f"<tr><td>{e(name)}</td><td>{label(value)}</td><td>{sources(ids, prefix)}</td></tr>"
                )
            out.append("</tbody></table></div>")
    out.append("</div></details>")
    return "".join(out)


def history(view):
    rows = []
    for number, layer in enumerate(view["reach"]["layers"]):
        for edge, outcome in zip(layer, view["proposals"][number]):
            changes = []
            for s, (a, b) in enumerate(zip(edge["parent"], edge["proposal"])):
                if a != b:
                    changes.append(
                        f"{STATE_NAMES[s]}<br><b>{view['programs'][a]} → {view['programs'][b]}</b>"
                    )
            changes = "<br>".join(changes) or "No edit proposed"
            margin = (
                f"{edge['low']:+d}"
                if edge["low"] == edge["high"]
                else f"{edge['low']:+d} to {edge['high']:+d}"
            )
            rows.append(
                f"<tr><td>{number + 1}</td><td>{changes}</td><td>{edge['n']}</td><td>{margin}</td><td><b>{outcome}</b></td></tr>"
            )
    if not rows:
        return '<p class="note">The supervised policy is active. No validation round is in effect.</p>'
    return (
        '<div class="scroll"><table><thead><tr><th>Round</th><th>Proposed change</th><th>Judgments</th><th>Gain</th><th>Decision</th></tr></thead><tbody>'
        + "".join(rows)
        + '</tbody></table></div><p class="quiet">Gain counts extra correct validation decisions. Strictly positive gains promote the change.</p>'
    )


def trace(m, text, *, scope=""):
    """One snapshot of all reachable programs and records used to vote."""
    with m._transaction():
        q = m._question(text, scope)
        view = m._serve
        obs = view.observe(q)
        counts = Counter(p[obs.state] for p in view.reach.final)
        entries = []
        for index, n in sorted(counts.items()):
            hits = obs.hits[index]
            votes = hits if view.reader == "plurality" else hits[:1]
            value = obs.choices[index]
            matching = [uid for uid in votes if view.index.sources[uid].value == value]
            other = [uid for uid in votes if uid not in matching]
            if bool(value) != bool(matching):
                raise ValueError("decision without a matching source")
            entries.append(
                dict(
                    program=PROGRAMS[index],
                    policies=n,
                    value=value,
                    ranked=list(hits),
                    matching=matching,
                    other_votes=other,
                    unread=list(hits[len(votes) :]),
                )
            )
        return dict(version=m._version, reader=view.reader, state=obs.state, programs=entries)


def vote_table(answer, prefix):
    trace_data = answer["trace"]
    if trace_data["reader"] != "plurality":
        return ""
    rows = []
    for row in trace_data["programs"]:
        rows.append(
            f"<tr><td>{e(row['program'])}</td><td>{label(row['value'])}</td>"
            f"<td>{sources(row['matching'], prefix)}</td>"
            f"<td>{sources(row['other_votes'], prefix)}</td></tr>"
        )
    return (
        '<p>Votes by retrieval rule</p><div class="scroll"><table><thead><tr>'
        "<th>Rule</th><th>Decision</th><th>Matching evidence</th><th>Other votes</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
        '<p class="quiet">Each record casts one vote within a rule. Ties go to the first ranked value.</p>'
    )


def decision(answer, prefix):
    state = answer["status"]
    status = {
        "ambiguous": "Unresolved",
        "certified": "Identified",
        "decline": "Identified decline",
    }[state]
    out = [
        f'<section class="decision {state}"><div class="line"><span class="flag">{status}</span><span>{answer["policies"]} possible {"policy" if answer["policies"] == 1 else "policies"}</span></div>'
    ]
    if state == "ambiguous":
        a, b = answer["witnesses"]
        ask = answer["audit"]["ask"]
        out.append("<h2>One judgment can change this answer</h2>")
        out.append(
            '<p>These two possible histories share every other label. The differing values below are hypothetical.</p><div class="pair">'
        )
        for row in (a, b):
            alternative = label(row["hypothetical_labels"][ask])
            if row["hypothetical_labels"][ask] not in answer["judgment_choices"]:
                alternative = "another unlisted value"
            out.append(
                f"<div><small>If {link(ask, prefix)} resolves to {alternative}</small><strong>{label(row['answer'])}</strong>"
            )
            out.append(
                "Evidence &nbsp; "
                + sources([row["citation"]] if row["citation"] else [], prefix)
                + "</div>"
            )
        audit = answer["audit"]
        structural = answer["structural"]
        n = min(audit["worst"], structural["upper"])
        lo = max(audit["lower"], structural["lower"])
        if lo > n:
            raise ValueError("workspace changed or certificates disagree")
        size = str(n) if lo == n else f"{lo}–{n}"
        recommended = structural["ask"] if structural["upper"] < audit["worst"] else ask
        out.append(
            f"</div><p>Ask next &nbsp; {link(recommended, prefix)} &nbsp; · &nbsp; Worst-case follow-up count &nbsp; <b>{size}</b> &nbsp; · &nbsp; Fixed list &nbsp; {sources(answer['fixed_questionnaire'], prefix)}</p>"
        )
    else:
        out.append(f"<h2>{label(answer['value'])}</h2>")
        out.append(
            "<p>Supporting records &nbsp; "
            + sources(
                sorted({k for x in answer["trace"]["programs"] for k in x["matching"]}), prefix
            )
            + "</p>"
        )
    out.append(vote_table(answer, prefix))
    out.append(
        f'<p class="quiet">Routing state &nbsp; {STATE_NAMES[answer["state"]]}. Identification means all compatible replays agree. It does not establish task correctness.</p></section>'
    )
    return "".join(out)


def snapshot(m, text, scope, prefix, *, specific=None):
    view = m.inspect()
    answer = m.answer(text, scope=scope, explain=True) if text else None
    focus = [] if not specific else [specific]
    if answer:
        answer["trace"] = trace(m, text, scope=scope)
        if answer["status"] == "ambiguous":
            qid = answer["audit"]["ask"]
            answer["judgment_choices"] = set(m.inspect(qid)["current"]["choices"])
            answer["structural"] = asdict(advise(m, text, scope=scope))
        focus.extend(uid for opt in answer["options"] for uid in opt["sources"])
        focus.extend(answer.get("fixed_questionnaire", []))
        focus.extend(uid for ids in answer["programs"].values() for uid in ids)
    ordered = list(dict.fromkeys(focus + view["lessons"] + view["pending"] + view["inputs"]))
    selected = ordered[:96]
    panels = []
    for uid in selected:
        info = m.inspect(uid)
        panels.append(artifact(m, uid, info, prefix, view["programs"]))
    if m.inspect()["version"] != view["version"]:
        raise ValueError("workspace changed while reading")
    decision_html = decision(answer, prefix) if answer else ""
    more = (
        "<p>Showing 96 records. Use the record field to bring another ID into view.</p>"
        if len(ordered) > 96
        else ""
    )
    return f"""<div class="line meta"><span>Revision {view["version"]} &nbsp; / &nbsp; Round {view["cutoff"]} of {view["rounds"]}</span>
        <span>{len(view["inputs"])} sources &nbsp; · &nbsp; {len(view["lessons"])} judgments &nbsp; · &nbsp; {view["retired"]} retired</span></div>
        {decision_html}<div class="grid"><section class="rounds"><h2>Policy revisions</h2>{history(view)}
        <details><summary>Active retrieval programs</summary>{program_table(view)}</details></section>
        <section class="records"><h2>Evidence and feedback</h2>{more}{"".join(panels) or "<p>Empty workspace</p>"}</section></div>"""


def program_table(view):
    rows = []
    for s, name in enumerate(STATE_NAMES):
        values = sorted({view["programs"][p[s]] for p in view["reach"]["final"]})
        rows.append(f"<tr><td>{name}</td><td>{', '.join(values)}</td></tr>")
    return (
        "<table><thead><tr><th>Routing state</th><th>Possible choices</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def page(body):
    css = Path(__file__).with_name("workbench.css").read_text()
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
        <title>MemHelix · Decision inspector</title><style>{css}</style>
        <header><b>MemHelix</b><span>Decision inspector</span></header><main>{body}</main></html>""".encode()


class Tour:
    def __init__(self, m):
        self.m = m
        self.sequence = enumerate(demo(m), 1)
        self.step = -1
        self.next()

    def next(self):
        if self.step + 1 >= len(STEPS):
            raise ValueError("demonstration has ended")
        self.step += 1
        stop, name, scope, self.note = STEPS[self.step]
        for i, _ in self.sequence:
            if i == stop:
                break
        if self.step == len(STEPS) - 1:
            list(self.sequence)
        self.scope = scope
        self.text = "invoice" if scope == "invoice" else "finish"
        self.title = name

    def heading(self, offline=False):
        stop = (
            ""
            if offline or self.step == len(STEPS) - 1
            else f'<form method="post" action="/next"><input type="hidden" name="stage" value="{self.step}"><button>Next step →</button></form>'
        )
        return f"""<div class="line"><div><div class="overline">Generated print order &nbsp; · &nbsp; {self.step + 1} / {len(STEPS)}</div>
           <h1>{e(self.title)}</h1></div>{stop}</div><p class="subtitle">{e(self.note)}</p>"""


def preview(dest):
    """Only the bundled synthetic example can be exported."""
    links = []
    stories = []
    rules = []
    with Manager() as m:
        t = Tour(m)
        for step in range(len(STEPS)):
            if step:
                t.next()
            key = f"s{step}"
            checked = "checked" if step == 1 else ""
            links.append(
                f'<input class="tab" type="radio" id="{key}" name="stages" {checked}><label for="{key}">{step + 1} {e(t.title)}</label>'
            )
            rules.append(f"#{key}:checked ~ #{key}-panel{{display:block}}")
            body = snapshot(m, t.text, t.scope, key)
            stories.append(
                f'<article class="stage" id="{key}-panel">{t.heading(True)}<p class="query">Request &nbsp; <b>{e(t.text)}</b> &nbsp; / &nbsp; Order &nbsp; <b>{e(t.scope)}</b></p>{body}</article>'
            )
    content = page("<style>" + "".join(rules) + "</style>" + "".join(links + stories))
    with Path(dest).open("xb") as f:
        f.write(content)


def live(m, tour=None, params=None):
    params = params or {}
    text = params.get("text", tour.text if tour else "")
    scope = params.get("scope", tour.scope if tour else "")
    specific = params.get("uid", "")
    heading = tour.heading() if tour else "<h1>Inspect a decision</h1>"
    search = f'''<form class="search" method="post" action="/inspect">
        <label>Request<input name="text" value="{e(text)}" placeholder="What do you need to recall?"></label>
        <label>Exact scope<input name="scope" value="{e(scope)}" placeholder="Optional"></label>
        <label>Record ID<input name="uid" value="{e(specific)}" placeholder="Optional"></label>
        <button>Inspect</button></form>'''
    return page(heading + search + snapshot(m, text, scope, "current", specific=specific))


def endpoint(m, tour=None):
    class Handler(handler(None)):
        def do_GET(self):
            if not self.valid_origin():
                return self.send(403, {"error": "local access only"})
            if self.path == "/health":
                return self.send(200, {"ok": True})
            if self.path != "/":
                return self.send(404, {"error": "not found"})
            self.respond()

        def do_POST(self):
            if not self.valid_origin():
                return self.send(403, {"error": "local access only"})
            self.respond()

        def respond(self):
            try:
                if self.command == "GET":
                    return self.send(200, live(m, tour), "text/html; charset=utf-8")
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 <= size <= 12 * 1024 * 1024:
                    return self.send(413, {"error": "invalid length"})
                content = self.headers.get_content_type()
                raw = self.rfile.read(size)
                if self.path.startswith("/v2/"):
                    if content != "application/json":
                        return self.send(415, {"error": "expected application/json"})
                    args = json.loads(raw)
                    op = self.path[4:]
                    if tour and op not in (
                        "inspect",
                        "answer",
                        "validate",
                        "original",
                        "schedule",
                        "questionnaire",
                        "queue_budget",
                        "trace",
                    ):
                        return self.send(405, {"error": "use the demo step control"})
                    if not isinstance(args, dict) or "op" in args:
                        raise ValueError("expected an argument object")
                    if op == "trace":
                        return self.send(200, {"result": trace(m, **args)})
                    if op == "questionnaire":
                        return self.send(200, {"result": inspect_questions(m, **args)})
                    if op == "queue_budget":
                        pairs = args.get("requests")
                        if set(args) != {"requests"} or not isinstance(pairs, list):
                            raise ValueError("expected a list of [text, scope] pairs")
                        result = queue_budget(m, pairs)
                        return self.send(200, {"result": dict(asdict(result), exact=result.exact)})
                    if op == "schedule":
                        return self.send(200, {"result": asdict(advise(m, **args))})
                    return self.send(200, {"result": execute(m, {"op": op, **args})})
                if content != "application/x-www-form-urlencoded":
                    return self.send(415, {"error": "expected form fields"})
                params = {
                    k: v[0] for k, v in parse_qs(raw.decode(), keep_blank_values=True).items()
                }
                if self.path == "/next" and tour:
                    if params.get("stage") != str(tour.step):
                        return self.send(409, {"error": "refresh the example"})
                    tour.next()
                    self.send_response(303)
                    self.send_header("Location", "/")
                    self.end_headers()
                    return
                if self.path == "/inspect":
                    return self.send(200, live(m, tour, params), "text/html; charset=utf-8")
                self.send(404, {"error": "unknown endpoint"})
            except KeyError:
                self.send(404, {"error": "no current record or operation"})
            except (ValueError, TypeError, OverflowError):
                self.send(400, {"error": "invalid request or state"})
            except Exception:
                self.send(500, {"error": "unable to complete operation"})

    return Handler


class Client:
    def __init__(self, port=8766):
        self.url = f"http://127.0.0.1:{int(port)}/v2/"

    def request(self, op, **args):
        if isinstance(args.get("body"), bytes):
            args["body_b64"] = base64.b64encode(args.pop("body")).decode()
        req = Request(
            self.url + op, json.dumps(args).encode(), {"Content-Type": "application/json"}
        )
        with urlopen(req, timeout=30) as response:
            return json.load(response)["result"]

    def inspect(self, uid=None):
        return self.request("inspect", uid=uid)

    def original(self, uid):
        return base64.b64decode(self.request("original", uid=uid)["body_b64"], validate=True)

    def add(self, kind, body, **options):
        return self.request("add", kind=kind, body=body, **options)

    def correct(self, uid, kind, body, **options):
        return self.request("correct", uid=uid, kind=kind, body=body, **options)

    def withdraw(self, *uids):
        return self.request("withdraw", ids=list(uids))

    def answer(self, text, *, scope="", explain=False):
        return self.request("answer", text=text, scope=scope, explain=explain)

    def issue(self, text, *, split, scope="", parents=()):
        return self.request("issue", text=text, split=split, scope=scope, parents=parents)

    def deliver(self, uid, *, label=None, success=None, parents=()):
        return self.request("deliver", uid=uid, label=label, success=success, parents=parents)

    def adjudicate(self, uid, label, *, parents=()):
        return self.request("adjudicate", uid=uid, label=label, parents=parents)

    def correct_label(self, uid, label, *, parents=()):
        return self.request("correct_label", uid=uid, label=label, parents=parents)

    def seal(self):
        return self.request("seal")

    def rollback(self, cutoff):
        return self.request("rollback", cutoff=cutoff)

    def rebuild(self):
        return self.request("rebuild")

    def validate(self):
        return self.request("validate")

    def trace(self, text, *, scope=""):
        return self.request("trace", text=text, scope=scope)

    def questionnaire(self, text, *, scope="", uid=None):
        return self.request("questionnaire", text=text, scope=scope, uid=uid)

    def queue_budget(self, requests):
        return self.request("queue_budget", requests=requests)

    def schedule(self, text, *, scope=""):
        return self.request("schedule", text=text, scope=scope)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("demo", "serve", "preview"))
    p.add_argument("--db", type=Path)
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--output", type=Path, default=Path("decisions.html"))
    args = p.parse_args()
    if args.action == "preview":
        if args.db:
            p.error("preview accepts generated evidence only")
        return preview(args.output)
    if (args.action == "serve") != bool(args.db):
        p.error("provide --db for serve and omit it for the in-memory demo")
    with Manager(args.db or ":memory:") as m:
        tour = Tour(m) if args.action == "demo" else None
        with HTTPServer(("127.0.0.1", args.port), endpoint(m, tour)) as server:
            print(f"Open http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
