# MemHelix

**Change how memory is indexed. Keep control of the evidence.**

MemHelix is a local Python service for tracing an answer back to a conversation, image, document or delayed task receipt. The manager learns which terms to index. You can switch policies while the store is open and inspect what changed. A rollback recompiles the earlier policy against the sources still valid today.

This is a research preview for trusted local use. Its small open-weight manager and two extractive readers run on CPU. It measures image palette colors, reads PDF text layers and selects literal values or sentences. It has no general visual question answering, hosted judge or autonomous external actions.

## Try a migration

Python 3.11 or newer is required.

```sh
git clone https://github.com/nazeeh111/MemHelix.git
cd MemHelix
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
memhelix demo --db example.sqlite
memhelix serve --db example.sqlite
```

Open [the local revision inspector](http://127.0.0.1:8765/). Ask **Orchid image color?** and inspect the original PNG and measured RGB. Ask **Orchid meeting room?** to find the corrected value `Indigo`. The demo generates its inputs and requires a fresh path. Run `memhelix demo` without a path for a disposable check.

The first switch inspects seven records. A courier result arrives later. The room changes, a booking and its derived summary are deleted, and the demo rebuilds, rolls back, and reapplies the promoted manager. It verifies three withdrawn terms and five current answers with source IDs. Revision history contains policy and count information. Historical payloads are never restored.

Run `memhelix trials` to see the proposed edits and gate decisions behind the shipped policy. For a portable recorded walkthrough, use `memhelix preview walkthrough.html` with a new filename. Only generated demo records go into that file.

## Embed it

```python
from memhelix import Memory
from memhelix.receipts import receipt

with Memory(":memory:") as memory:
    job = memory.put("task", "Orchid courier request = Wren")
    assert receipt(memory, job)["state"] == "pending"
    result_id = memory.put("outcome", "Orchid courier confirmed outcome = North-19",
                         parents=[job])
    answer = receipt(memory, job)
    print(answer["action"], memory.inspect(result_id)["parents"])
    memory.delete(job)
    assert not memory.ask("North-19")["evidence"]
```

Use the [SDK and service reference](docs/service.md) for sessions, verification, source expiry, correction scope, and the JSON interface. `memhelix stdio --db local.sqlite` offers the same operations without a listening socket.

## Training and evidence

The [evaluation contract](docs/protocol.md) describes the reconstruction of [MemRSI](https://arxiv.org/abs/2611.36706), independent promotion tests and controls. The packaged starting policy and promoted policy come from the first specified seed. [Upstream checks](results/upstream.json) replay released decision records and validate teacher transactions. These checks do not reproduce the authors' GPU training or judge calls. The full comparison is in progress.

```sh
python -m unittest discover -v
MEMHELIX_TCP_TEST=1 python -m unittest tests.test_api -v
```

[MIT license](LICENSE) for original code and our numeric model files. External benchmark data and upstream code stay in their original repositories. See [data and model provenance](docs/provenance.md).
