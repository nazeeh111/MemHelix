# A local memory manager that can revise what it learned

Start with a generated print order. Each step uses real SQLite transactions, a decoded conversation, a PNG swatch, a text-layer PDF and a delayed receipt. Closing the process discards the in-memory example.

```sh
python3 -m pip install .
memhelix-view demo
```

Open [the decision inspector](http://127.0.0.1:8766/) and choose **Next step**. After the first missing judgment, the two explanations differ on one label. The manager can still answer an unrelated invoice question. After adjudication, the model follows a printer receipt. Withdrawing a training source eventually removes the reason for that change. Expand a judgment to see the order of sources retrieved by every program, including rejected alternatives. A green identification means the replayed policies agree. They can agree on a wrong answer.

The [portable example](../downloads/decisions.html) has the same nine states and works offline after download. Generate a copy using `memhelix-view preview --output decisions.html`. This export always uses generated data. It never opens an application database.

For a terminal-only run, use `memhelix-evolve demo --step --db tour.sqlite` on a fresh path. Inspect the resulting live records with `memhelix-evolve inspect --db tour.sqlite` or `memhelix-view serve --db tour.sqlite`. Validate extraction, indices, dependencies, votes and current deployment with `memhelix-evolve validate --db tour.sqlite`.

## SDK

One `Manager` owns a local workspace. Open a separate database per trust boundary and one handle per thread. The original `memhelix.Memory` service uses a different format. The adaptive service refuses to upgrade a foreign database. Work on a new path.

```python
from memhelix.evolution import Manager

with Manager(":memory:") as m:
    request = m.add("chat", b"Draft blue", value="blue", scope="order-8")
    first = m.answer("finish", scope="order-8", explain=True)
    assert first["value"] == "blue"
    sample = m.add("document", b"Quoted red", value="red", scope="order-8")
    prior = m.inspect(sample)
    assert m.original(sample) == b"Quoted red"
    amended = m.correct(sample, "document", b"Quoted green", value="green", scope="order-8")
    m.withdraw(request)
    m.rebuild()
    m.rollback(0)
    assert m.answer("finish", scope="order-8")["value"] == "green"
    assert m.validate()
```

The scope is an exact entity or slot identifier. A nonempty scope makes every record with that scope eligible, including zero lexical overlap. Use a separate scope per question that should have only one answer. Without a scope, lexical programs require a matching token or trigram. A manager can still choose a temporal program or decline. Use `explain=True` to see the evidence and the set of compatible answers. A request for a finish does not establish that any order was executed.

| Argument | Meaning |
|---|---|
| `kind` | `chat`, `document`, `image` or `outcome` |
| `body` | Bytes. Up to 8 MiB per item |
| `value` | Nonempty literal span of decoded text. Omit for images |
| `media_type` | `text/plain` by default. Also conversation JSON, PNG, JPEG and PDF as appropriate |
| `title` | Optional image cue, distinct from measured dominant color |
| `role` | Defaults to `user` for chat, `offer` for image or document, `result` for outcome. Use `example` for labeled examples |
| `parents` | Live evidence IDs. Required for outcomes and for any dependency the service should retire transitively |

A JSON chat is an array of objects with `role` set to `user` or `assistant` and a nonempty `content`. The image adapter measures the dominant color from a fixed palette. The document adapter reads the PDF text layer. It does not perform OCR. `inspect(id)` exposes extraction coordinates, source digest, parents, children, dependent judgments and historical retrieval lists. `original(id)` returns verified live bytes.

## Learning rounds

```python
from memhelix.evolution import Manager

with Manager(":memory:") as m:
    orders = [("first", "blue"), ("second", "pink"), ("review", "green"), ("today", "teal")]
    receipts = {}
    for scope, color in orders:
        source = m.add("chat", b"Draft lilac", value="lilac", scope=scope)
        receipts[scope] = m.add("outcome", ("Accepted " + color).encode(),
                                value=color, scope=scope, parents=[source])
        m.add("document", b"Quote red", value="red", scope=scope)

    for scope, color in orders[:2]:
        fit = m.issue("finish", scope=scope, split="fit")
        m.deliver(fit["uid"], label=color, parents=[receipts[scope]])

    gate = m.issue("finish", scope="review", split="gate")
    assert gate["decision"]["value"] == "lilac"
    m.deliver(gate["uid"], success=False)
    m.seal()
    pending = m.answer("finish", scope="today", explain=True)
    assert pending["status"] == "ambiguous"
    assert pending["audit"]["ask"] == gate["uid"]
    m.adjudicate(gate["uid"], "green", parents=[receipts["review"]])
    assert m.answer("finish", scope="today")["value"] == "teal"
    m.withdraw(receipts["first"])
    assert m.answer("finish", scope="today")["value"] == "lilac"
    assert m.validate()
```

Use separate examples for fitting and promotion. Choose a role before issuing a request. Each ID accepts one delivery. Assign a true external label to fit examples. For validation, deliver a label or a Boolean outcome of a single observed action. A known miss excludes only the logged action. An unknown action cannot be turned into a success bit. `""` is a deliberate decline. `None` means there is no unique replay answer. A withheld outcome is neither an observation nor permission to carry out a task.

| Method | Effect |
|---|---|
| `issue(text, split=..., scope=..., parents=...)` | Record a pending request, its actual action if any, and evidence support |
| `deliver(uid, label=..., parents=...)` | Deliver an independent class to the current open round |
| `deliver(uid, success=False)` | Record a logged validation miss with its source dependencies |
| `seal()` | Require at least one fit and one gate delivery. Freeze that batch and deploy all reachable programs |
| `adjudicate(uid, label, parents=...)` | Refine a missing validation label for a present replay. Reject replies inconsistent with the recorded miss |
| `correct_label(uid, label, parents=...)` | Retire an erroneous label. Insert the replacement under a new ID in the open round |
| `withdraw(*ids)` | Atomically retire records and dependents, repair past observations and redeploy |
| `correct(uid, kind, body, ...)` | Withdraw an old source and insert the valid replacement at the current tick |
| `rollback(n)` | Select the first n sealed rounds using current validity. Restore the latest cutoff before more training |
| `rebuild()` | Reconstruct the learner and serving representation from current inputs |
| `inspect()` | Return the current cutoff, IDs, proposals, margin bounds and possible policies |

A delayed observation is admitted on delivery. The reader always rebuilds historical evidence at the original request time. Use the same workspace to compare a past cutoff with a current one. A duplicate real-world question submitted with a new ID cannot be recognized as the same random variable automatically. Independence and the single-class reward model are caller obligations. A workspace defaults to 16 rounds. Set `epochs` between 1 and 256 on creation. The prior and downstream reader (`first` or `plurality`) are also fixed on creation. A path limit of 65,536 parent nodes or 262,144 policy pairs can stop a search. A bounded question planner may return a conservative upper bound marked `exact=false`. See the [proof and examples](replay.md).

## Choosing the next judgment

The inspector combines two independent cost bounds. The first uses a bounded minimax search. The second looks at which future labels are shared by the branches of a revision. It can prove a budget without enumerating all the possible questionnaires. The inspector recommends the first question from the smaller upper bound. The two histories displayed are witnesses for the original search. A tighter plan can start with a different judgment.

From the SDK, use `from memhelix.strategy import advise` followed by `advise(m, "finish", scope="today")`. This is read-only. Its `lower` and `upper` describe worst-case cost. `fixed` is the minimum number of judgments needed if all questions have to be chosen in advance. `ask` is the ID to adjudicate next. Recompute after receiving the reply. The structural method is available at `POST /v2/schedule` with `text` and optional `scope`. See the [theory and concrete limits](questionnaires.md).

## Reading the source list

`answer` groups all compatible policies by answer. Each option lists the records that contributed to that choice. With the first reader these are the top results. With the plurality reader these include **every vote**, even a vote for a different value. Removing a dissenting vote could change a tie. The inspector separates matching evidence from other votes.

```python
from memhelix.evolution import Manager
from memhelix.workbench import trace

with Manager(reader="plurality") as m:
    for color in ("blue", "blue", "green"):
        m.add("chat", color.encode(), value=color, scope="job")
    record = trace(m, "status", scope="job")["programs"][0]
    assert record["value"] == "blue"
    assert len(record["matching"]) == 2 and len(record["other_votes"]) == 1
    for uid in record["ranked"]:
        print(m.inspect(uid)["data"]["span"], m.original(uid))
```

The equivalent HTTP request is `POST /v2/trace` with `text` and optional `scope`. The Python HTTP client exposes `client.trace(text, scope=...)`. In one snapshot, `ranked` lists every returned source in order, `matching` and `other_votes` partition the records actually read, and `unread` lists any remaining candidates. `policies` counts reachable policies selecting that program. Keep the groups separate. Voting is within each rule, never across different rules. Trace IDs refer to the returned workspace version and can be withdrawn by a later edit.

## Which missing judgments actually matter?

The read-only [canonical comparison](canonical.md) returns the smallest set of judgments that would determine one answer if every question had to be selected in advance. Some requests need no questions even while other decisions are ambiguous. The fixed questionnaire is a different objective from the worst-case adaptive budget above.

```python
from memhelix.canonical import inspect_questions
from memhelix.evolution import Manager

with Manager() as m:
    first = m.add("document", b"cedar crest hub town atlas green", value="green")
    second = m.add("document", b"crest cedar red", value="red")
    fit = m.issue("cedar crest", split="fit")
    m.deliver(fit["uid"], label="green")
    gate = m.issue("cedar crest", split="gate")
    m.deliver(gate["uid"], success=False)
    m.seal()
    proof = inspect_questions(m, "cedar crest", uid=gate["uid"])
    assert proof["fixed"] == [gate["uid"]]
    for world in proof["hypothetical"]:
        print(world["value"], world["labels"], m.inspect(world["citation"]))
    m.withdraw(first)
    assert inspect_questions(m, "cedar crest")["fixed"] == []
```

Use `POST /v2/questionnaire` with `text` and optional `scope`. The result includes `fixed`, a list of judgment IDs, and `alternatives`, the current possible outputs with source IDs. Pass a member of `fixed` as `uid` to obtain two `hypothetical` completions. Each hypothetical label dictionary covers only unknown judgments. The reserved spelling beginning with `_other_` that is absent from that row's choices and failed action stands for a class outside the given alternatives. The assignment is an explanation of disagreement. It is never entered as a fact. Recompute after every edit.

## Price a group of pending decisions

When several decisions depend on the same missing judgment, paying for that judgment once can settle all of them. The example uses one snapshot and the generated data from the walkthrough. Each pair contains the request text and its scope.

```python
from memhelix.evolution import Manager
from memhelix.evolution.demo import demo
from memhelix.spectrum import queue_budget

requests = [("finish", "today"), ("finish", "review")]
with Manager() as m:
    for step, detail in demo(m):
        if step == "Two possible histories":
            plan = queue_budget(m, requests)
            assert plan.exact and plan.lower == plan.upper == 1
            assert plan.ask == detail["audit"]["ask"]
            print(m.inspect(plan.ask))
        if step == "Adjudicated result":
            assert queue_budget(m, requests).upper == 0
            break
```

The SDK call and its HTTP counterpart `client.queue_budget(requests)` are read-only. For JSON over HTTP, POST `{"requests":[["finish","today"],["finish","review"]]}` to `/v2/queue_budget`. The response includes the fixed list size, lower and upper bounds on the worst-case cost, whether the bounds agree, and the ID of the next judgment to investigate. An empty queue costs zero. Duplicate requests do not add a second charge.

The `degree` field is a mathematical lower bound. It can be less than the required number of labels. The planner also uses a structural bound and, when needed, tests first questions with up to 256 replies in total. If `capped` is true, a calculation reached a resource limit. A missing degree leaves the independent bounds available. The service returns no plan if it cannot build the policy graph or paired reachability proof. On the Python side set `max_replies=0` to skip looking ahead, or lower `max_bits`, `max_cells` and `max_transitions` to limit each degree computation. The HTTP service uses the defaults. Recompute after a reply or a source edit. The cost assumes that the live evidence and policies stay fixed except for the acquired labels.

Read the [calculation](spectrum.md) and [queue study](batch.md) for the independence assumptions, exact arithmetic and examples. A cost of zero means all compatible replays agree. They can agree on an incorrect answer.

## When more than one action can succeed

The service's class model is appropriate only when there is one correct value per request. For an exercise where several actions might all succeed, the optional `memhelix.reward_bits.BinaryReplay` module instead leaves unmeasured rewards independently unknown. This sensitivity analysis was added separately after registration. It does not change the evaluation or the persistent manager.

```python
from memhelix.evolution import Rule
from memhelix.reward_bits import Feedback, BinaryReplay

actions = ("a", "b")
rows = [
    Feedback("fit", 0, "fit", 0, actions, (("a", False), ("b", True))),
    Feedback("x", 0, "gate", 0, actions, (("a", True),)),
    Feedback("y", 0, "gate", 0, actions, (("a", False), ("b", True))),
]
r = BinaryReplay(Rule(((1, 0),)), 1, rows)
assert r.policies() == ((0,), (1,))
key, budget = r.budget()
assert key == ("x", "b") and budget.lower == budget.upper == 1
print(r.witnesses(*key))
```

If only one action could succeed, the hit on A at x would rule out B there. Combined with the win for B at y, the comparison would tie and A would stay. If both could succeed, B could tie at x and win the comparison. The missing bit is a formal question and may be impossible to measure retrospectively.

The input is a reconstructed, currently permitted set of program outputs and independently observed reward bits. Every distinct action must have a measured reward in the fit stream. Validation may be partial. All programs selecting the same action share one reward. The helper executes no actions, performs no causal inference and stores nothing on disk. Reconstruct its input after any withdrawal. No bound applies if rewards across requests are coupled or if one answer changes subsequent events.

## Local HTTP and JSON lines

Run `memhelix-view serve --db workspace.sqlite` to open an application database on loopback. This trusted local service is single-threaded. It has no login, remote deployment or TLS. Every local process with access to the port can read or mutate the workspace. The generated demo allows only read operations through its API. Do not expose the port externally.

```python
from memhelix.workbench import Client

client = Client(port=8766)
uid = client.request("add", kind="chat", body=b"Desk violet", value="violet", scope="desk")
print(client.request("answer", text="color", scope="desk", explain=True))
client.request("withdraw", ids=[uid])
assert client.request("validate")
```

POST a JSON object of keyword arguments to `/v2/<operation>`. Use `uid` for a single ID, `ids` for a withdrawal list and `cutoff` for rollback. Pass `body` as UTF-8 text or `body_b64` as Base64. Original bytes are returned in `body_b64`. Successful responses have a `result` field. Invalid inputs, missing items and incompatible state return an error. `GET /health` checks the listener. The web inspector renders a view of at most 96 records and accepts a full ID to bring an item into focus.

For pipes, run `memhelix-evolve rpc --db workspace.sqlite`. Put the operation in an `op` field and send one JSON object per line. Replies contain `ok` and either `result` or `error`.

```json
{"op":"answer","text":"status","scope":"job-21","explain":true}
```

## What withdrawal covers

Current records, parent links, program lists, labels, sufficient statistics, deployed features and decisions are covered. Application authors must mark copied content and derived feedback with parents. Do not put sensitive content in an independent query, label or scope and expect an unrelated withdrawal to find it. Previously issued responses, screenshots, independent copies, browser history, backups, a second process's memory before its next request and physical erasure from storage are outside this guarantee. Current handles refresh at transaction boundaries. Reopening recompiles from current inputs. Never use an earlier database backup as a policy rollback.

## Run the entire walkthrough through HTTP

In one terminal start `memhelix-view serve --db tour-http.sqlite` on a fresh path. The following client writes generated records into that **empty** workspace. The demonstration refuses an existing history. Each operation goes over the ordinary HTTP interface. Run it in a second terminal with the package installed.

```python
from memhelix.evolution.demo import demo
from memhelix.workbench import Client

client = Client()
for step, response in demo(client):
    print(step, response)
    if step == "Two possible histories":
        key = response["audit"]["ask"]
        print(client.questionnaire("finish", scope="today", uid=key))
assert client.answer("finish", scope="tomorrow")["value"] == "orange"
assert client.validate()
```

Stop the server with Ctrl-C and reopen the same database with `memhelix-evolve validate --db tour-http.sqlite`. The client also supports `original(uid)` for original bytes and `inspect(uid)` for the source digest, extraction locator, parents, dependent lessons and children. The HTTP study uses generated examples only. No printing job is sent.
