# Working with a live store

Create one `Memory(path, space="default", manager=None)` per logical space. A new space starts on the packaged promoted model unless you pass a `Manager`. Reopening uses the stored weights. Each space has its own clock, source IDs, withdrawals, policy and revisions. Spaces are namespaces for one trusted operator. They provide no authentication boundary.

## Operations

Use Python methods or send a JSON object with the same keyword arguments to `POST /v1/<operation>` on the loopback server. The response contains `result` or `error`. HTTP status codes include 200, 400, 404, 413 and 415. The HTTP SDK uses `Client(port=8765).request(operation, **args)`. In the stream service, send one object per line and read one response per line.

```sh
printf '%s\n' '{"operation":"put","args":{"kind":"chat","body":"Pine meeting room = Indigo"}}' \
  '{"operation":"ask","args":{"question":"Pine meeting room?"}}' | memhelix stdio --db new.sqlite
```

| Operation | Arguments and behavior |
| --- | --- |
| `put` | `kind`, `body`, optional `title`, `media`, `parents`, `at`. Returns the new source ID. Declare every input to a derived observation as a parent. |
| `put_session` | `entries` with the same fields except `at`. One optional outer `at`. Commits all entries or none. Writers see the same strictly earlier prefix. |
| `advance` | Move the availability clock forward, optionally to `at`. Each write defaults to the next tick. Equal ticks share a session. |
| `ask` | `question`, optional `reader` (`linear` or `quadratic`), `action` boolean. Returns a citation, top three ranked IDs and matched terms. A null answer means the reader declined. A select action is data for the caller, never executed here. |
| `list`, `revisions`, `storage`, `audit` | Current sources, revision receipts, byte accounting, and a fresh check of visible cards, links and raw sources. No arguments. |
| `inspect` | `uid` and optional `raw=true` to include `body_b64`. View text, extraction locator, SHA-256, parent links, materialization revision, current plan and index keys. |
| `verify` | `uid` and original bytes as `body`. Check digest and repeat extraction. |
| `correct` | `uid`, `body` and optional `media`, `title`, `parents`, `at`. Atomically retire the prior version and descendants, returning a new ID. A metadata-only correction can reuse identical bytes. |
| `delete` | `uid`, optional `at`. Retire the root and every declared descendant. Returns their IDs. |
| `expire` | `uid`. Remove original bytes while retaining extracted evidence and the digest. This simulates a missing source. Use delete to forget. |
| `migrate` | `manager` (Python object, or packaged name `starter` or `manager` over JSON), optional `expected` revision and `mode` (`selective` or `rebuild`). |
| `rollback` | `revision` and optional `expected`. Recompile that policy over current evidence as a new revision. |

Plain UTF-8 text is the default for chat, document, task and outcome. Use `application/json` and a serialized list of role/content objects for chat. Use `application/pdf` for a text PDF, `image/png` or `image/jpeg` for an image. In HTTP or JSON lines replace a binary body with `body_b64`. The Python SDK accepts bytes. A client title is an annotation, separate from the original bytes. For images, title text and a measured approximate palette color form the observation. PDF positions are character offsets in extracted text. The digest covers the submitted bytes.

An outcome requires a live task parent with an earlier receipt clock. Supply the result only when actually received. The server has no access to the caller's wall clock or earlier decisions. Use one serialized writer timeline per space.

## Revision and withdrawal semantics

SQLite transactions serialize writers. Concurrent readers observe the previous or the committed state. A selective switch scans the live ledger in time order, recomputes each projection from retained evidence and rewrites only changed signatures. It still pays planning cost for every source. Rebuild decodes the available original bytes again, rewriting every eligible card. Entries with missing raw data and their descendants are excluded from that index. Surviving evidence can return on a selective switch or rollback after expiry. Deleted or corrected evidence cannot.

Raw bytes, extracted text, locators, card and postings for a withdrawn ID are removed from the live tables. An ID, digest and reason persist to block identical byte replay within the space. New write attempts with identical active bytes are rejected too. A metadata correction transfers the digest to its successor. Retained models contain no private service training data. No query or response log is maintained.

Deletion is scoped to the source and supplied dependency links. Independently entered paraphrases, backups, old database copies, snapshots already delivered to clients and external exports are outside that scope. No physical media erasure guarantee is made. Refresh the browser to read the current ledger after changes. Keep the database on a protected filesystem. The service binds to loopback, has no user authentication or encryption, and is for trusted local inputs only. Avoid untrusted files or exposing the port to a network.

To install a trained local JSON checkpoint, use `memhelix install --db example.sqlite path/to/model.json`. Models are finite numeric arrays and bounded recipe flags. No model-provided code is executed. The SDK does not train on your private database.
