# MemHelix

**Change how memory is indexed. Keep control of the evidence.**

MemHelix is a local Python service for tracing an answer back to a conversation, image, document or delayed task receipt. The manager learns which terms to index. You can switch policies while the store is open and inspect what changed. A rollback recompiles the earlier policy against the sources still valid today.

This is a research preview for trusted local use. Its small open-weight manager and two extractive readers run on CPU. It measures image palette colors, reads PDF text layers and selects literal values or sentences. It has no general visual question answering, hosted judge or autonomous external actions.

[Downloads](https://github.com/nazeeh111/MemHelix/releases) · [Study and null results](results/README.md) · [Paper](paper/paper.pdf) · [LaTeX](paper/arxiv-source.zip) · [Reproduce](docs/reproduce.md)

## Learn from a history you may need to correct

A document can change which retrieval rule a manager learns, even when the rule it tested was never shown to the user. The adaptive manager keeps those dependencies. Withdraw an item and it repairs past comparisons before serving again. When feedback is missing, it can still return decisions shared by every possible replay. If they disagree, it can show two explanations that differ in a single judgment.

Open the [nine-step walkthrough](downloads/decisions.html) after download, or run the live inspector on [localhost](http://127.0.0.1:8766/) with `memhelix-view demo`. The [adaptive SDK and HTTP guide](docs/adaptive.md) explains the feedback contract and the two examples below.

After installation from this branch, run the terminal example in a fresh local workspace.

```sh
memhelix-evolve demo --db governed.sqlite
memhelix-evolve inspect --db governed.sqlite
memhelix-evolve validate --db governed.sqlite
```

The example covers decoded conversations, PNG and PDF evidence, a delayed task result, label acquisition, correction, deletion and rollback. A certified action is the one that fresh replay would choose. It can be wrong about the task. The [mathematical contract](docs/replay.md) and [registered evaluation](docs/study.md) define the assumptions and comparisons. The linked version 0.1 paper and results below describe the earlier pilot.

## Try a migration

Use Python 3.11 or newer. The interactive demo runs a local HTTP server on a temporary port, prints the inspector URL, and pauses between changes.

```sh
git clone https://github.com/nazeeh111/MemHelix.git
cd MemHelix
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
memhelix demo --step
```

Open the printed URL. Ask **Orchid image color?** to inspect the original PNG and measured RGB. Select **Courier request** to watch the receipt change from pending to received. Press Enter in the terminal to advance and refresh the inspector. Trace **Orchid meeting room?** before and after the correction to see the answer change from `Lakeview` to `Indigo`.

Run `memhelix demo --live` for an unattended HTTP check or `memhelix demo` without a socket. To keep the generated example, use `memhelix demo --db example.sqlite` on a fresh path. Reopen it with `memhelix serve --db example.sqlite` and visit [the local inspector](http://127.0.0.1:8765/).

The first switch inspects seven records. A courier result arrives later. The room changes, a booking and its derived summary are deleted, and the demo rebuilds, rolls back, and reapplies the promoted manager. It verifies three withdrawn terms and five current answers with source IDs. Revision history contains policy and count information. Historical payloads are never restored.

Open **Development decisions** or run `memhelix trials` to see why each edit passed or failed. Use **Compare file** to check an original against its stored digest locally. For a portable recorded walkthrough, use `memhelix preview walkthrough.html` with a new filename. The file contains generated demo records and the packaged development results.

## Wait for a task receipt

Use an explicit task ID for completion checks. The general text reader can pick a related value before the result arrives. The task lookup suggests a value only for a single outcome linked exclusively to that task.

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

## What changed, and what survived?

The packaged manager has 706 parameters. A supervised write policy learns from projected teacher actions. State-conditioned group RL scores candidate plans against later answers. A second head uses failure reports to rank executable edits. Each candidate retrains for a fixed budget. A strict development gate keeps the parent unless supported utility increases and a withdrawal check passes.

On 64 generated migration histories, five seeds and two source conditions, the experiment opened 1,920 SQLite databases. **Complete originals gave the same utility after selective migration and rebuild.** The advantage appeared when eight originals expired but their extracted evidence remained available.

| With eight expired originals | Useful answers retained at switch | Later answers and actions correct |
| --- | ---: | ---: |
| Keep the old system | 100.0% | 68.6% |
| Rebuild from available originals | 62.1% | 77.2% |
| Selectively migrate | 100.0% | 93.2% |

Selective minus rebuild was **+15.96 points** on later utility, with a paired 95% interval of [15.59, 16.34]. The comparison gives selective migration more usable evidence under expiry.

**With access to the same extracted evidence, the accuracy gap vanished.** A [follow-up control](results/README.md#full-reindex-with-equal-evidence) discarded all postings and rebuilt them from retained extractions. All 320 pairs agreed on ordered search cards at the switch and per-history outcome counts. A full reindex wrote 22 cards per switch. Selective migration wrote 20.2 on average. Both scanned every live source.

Rolling back to the old policy after later sessions retained 99.0% of the earlier successes. All 30,720 repeated checks for retired IDs passed. [Deletion scope and verification](docs/validation.md) describe what those checks cover.

### Where the learned manager failed

* On a different 64-user generated test the selected manager scored 93.0%. A static full index with aliases tied it. Ranking every edit with the initial network while still training candidates selected the same checkpoints. Only the shared first edit passed. The writer settled on the detail plan for all 12,160 writes. The gain came from added vocabulary keys.
* The ordinary linear reader acted before delivery on all 1,920 pre-receipt probes. The task-ID lookup above was added separately, with its own [contract tests](results/receipt-check.json). The original failed results remain in the study.
* On four held-out Mem-Gallery histories the gated reconstruction scored 3.25 token-F1 points versus 11.31 for BM25. On six LoCoMo histories it scored 20.17. Always declining would score 22.44.

## Reproduce the comparisons

A [fresh training run](results/retraining.json) from the [pre-scoring code](https://github.com/nazeeh111/MemHelix/commit/14467508f1e37e97a103dd9e2e44471305e38bdc) reproduced all 229 checkpoint hashes and all 267 stage records across five seeds, excluding resource measurements. The check includes rejected proposals and their training traces.

This is a **partial reconstruction** of [MemRSI](https://arxiv.org/abs/2611.36706v2). It uses the released teacher batches, captioned episodes and executable credit routers, a different speaker split, small local models and lexical metrics. It does not replicate the authors' GPU run or judge scores. MemEvolve-R and Reglos-R are compatible mechanism controls. [Upstream checks](results/upstream.json) distinguish replay of released scores from new experiments. The [teacher replay](results/README.md#teacher-replay-after-the-study) executes all 69 released training batches with the original transaction code.

```sh
python -m unittest discover -v
MEMHELIX_TCP_TEST=1 python -m unittest tests.test_api -v
python -m research.freeze verify
python -m research.check_results
```

[Training and ablations](docs/reproduce.md) · [Scores](results/scores.csv) · [Costs](results/costs.md) · [Protocol](docs/protocol.md) · [Pre-test addendum](docs/supplement.md) · [Transport correction](docs/transport-erratum.md)

[MIT license](LICENSE) for original code and numeric checkpoints. The upstream corpora are separate and retain their own terms. See [data and model provenance](docs/provenance.md). Please use generated examples in [issue reports](https://github.com/nazeeh111/MemHelix/issues).
