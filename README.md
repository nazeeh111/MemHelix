# MemHelix

**If a source disappears, should a rule learned from it still win?**

MemHelix is a local memory service that learns which evidence to retrieve. A withdrawal can change the winner of a past comparison, even when the withdrawn record was never shown to a user. The service repairs those comparisons and tells you which answers are still determined. If two compatible histories disagree, inspect two histories that differ in one missing judgment.

[Paper](paper/paper.pdf) · [LaTeX source](paper/arxiv-source.zip) · [Decision inspector](downloads/decisions.html) · [Results explorer](downloads/evaluation.html) · [SDK and HTTP](docs/adaptive.md) · [Results](evidence/README.md) · [Reproduce](docs/run.md)

The permanent record is [10.5281/zenodo.25341704](https://doi.org/10.5281/zenodo.25341704). Citation metadata is in [CITATION.cff](CITATION.cff).

## Watch a decision change

Use Python 3.11 or newer. The example runs entirely on the local machine and needs no model download.

```sh
git clone https://github.com/nazeeh111/MemHelix.git
cd MemHelix
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
memhelix-view demo
```

Open [the inspector](http://127.0.0.1:8766/) and choose **Next step**. A customer's draft conflicts with a printer receipt. A failed inspection leaves the preferred rule uncertain. The manager can still answer an unrelated invoice question. Follow the missing judgment through adjudication, a delayed delivery, a correction and a rollback. Withdrawing a training receipt changes which rule wins.

For a terminal run, use `memhelix-evolve demo --step --db tour.sqlite` on a fresh path. For a portable example, download [decisions.html](downloads/decisions.html) and open it locally. The portable example contains only generated records.

## What the service can answer

| Status | What the service established |
|---|---|
| `certified` | All compatible replays return the displayed value. Inspect the matching sources and any dissenting votes. |
| `decline` | Every replay chooses to decline. |
| `ambiguous` | At least two compatible replays disagree. No answer is issued. Ask for an explanation to see two histories and the judgment that separates them. |

A certified answer can be wrong about the world. The guarantee is agreement with full retraining on surviving inputs under the [specified assumptions](docs/replay.md). The manager cannot infer how a different past action would have changed a real user's behavior.

## Install a representation, then withdraw the reason for it

```python
from memhelix.evolution import Manager

with Manager(":memory:") as m:
    longer = m.add("document", b"cedar crest hub town atlas green", value="green")
    shorter = m.add("document", b"crest cedar red", value="red")
    assert m.answer("cedar crest")["value"] == "red"

    for role in ("fit", "gate"):
        issued = m.issue("cedar crest", split=role)
        m.deliver(issued["uid"], label="green")

    m.seal()
    assert m.answer("cedar crest")["value"] == "green"
    m.withdraw(longer)
    m.rebuild()
    m.rollback(0)
    m.rollback(1)
    assert m.answer("cedar crest")["value"] == "red"
    assert m.validate()
```

The shorter record won both original queries. The longer document gave the phrase program a reason to win on a separate fit and validation decision. After withdrawal the program loses its advantage, so the service drops the phrase fields. The independent labels still say green. This is a small deterministic example of why replay agreement and real accuracy need separate tests.

Use `memhelix-view serve --db workspace.sqlite` for the local HTTP API and inspector or `memhelix-evolve rpc --db workspace.sqlite` for JSON lines. Run [the walkthrough through the Python HTTP client](docs/adaptive.md#run-the-entire-walkthrough-through-http) to exercise the same operations over HTTP. One workspace is one trust boundary. The network service has no authentication. Keep it on the trusted local machine. [Examples and operations](docs/adaptive.md) cover source provenance, delayed judgments, correction and audit budgets.

## Research

The manager learns a compact policy over executable retrieval programs. The [primary study](docs/study.md) tests disjoint histories and five orderings per history, with held-out evaluation after adaptation closed. The [questionnaire analysis](docs/questionnaires.md) gives a way to prove an adaptive audit budget from the structure of the learning history. A complete tree can require 63 fixed judgments or only six adaptive ones. That example uses a larger library than the service.

After random withdrawal, agreement on the next decision settled **25,397 of 29,400** requests. Waiting for agreement on the entire policy settled 13,920. All 25,397 agreed with fresh full-feedback training on surviving evidence. **6,434 still missed the task label.** These counts reuse 5,880 later questions across five orderings.

| What happened after uniform withdrawal? | Outcome |
|---|---|
| Recompute only requests with a deleted citation | Different terminal policy in 131 of 735 runs |
| Include the previously tested programs and state features | Different terminal policy in 6 of 735 runs |
| Refill every affected evidence list, including alternatives | Matched fresh reconstruction in all 735 runs |
| Test whether revision improved later accuracy | Full feedback gained 20.5 points on generated orders. A ridge control did better. Both intent intervals included zero. |

Dialogue shows why total accuracy is only part of the story. With full feedback, the manager correctly declined 820 more times but returned 304 fewer correct values. Accuracy rose 6.45 points while useful recall fell 5.37 points. On generated orders, both measures improved. See the [paired breakdown](evidence/diagnostics.csv). In a separate [validation comparison](evidence/README.md#isolating-the-validation-rule), approval tests changed 289 of 735 policies while the accuracy interval included zero on all four tasks.

An [exact comparison of promotion rules](docs/canonical.md) can find the smallest fixed questionnaire without walking pairs of policies. An [adaptive audit](docs/questionnaires.md) may need fewer judgments by choosing the next question after each reply. In the random-withdrawal supplement the structural bound was exact on 234 of 238 disputed requests and proved a saving in 32. A subsequent [degree calculation](docs/spectrum.md) settled all four open bounds. You can verify the nineteen-question example with `python -m study.parity`.

**Ask once for a queue.** The 147 queues of twelve requests contained 4,262 entries in their separate fixed lists. Sharing each judgment across the questions that needed it left 712 distinct entries within queues. Choosing questions adaptively brought the combined worst-case requirement to 684. The [batch API](docs/adaptive.md#price-a-group-of-pending-decisions) returns a lower bound, an achievable upper bound and the next judgment to investigate. Across [all five orderings](evidence/queue-orders.csv), sharing saved 23.36 list entries per queue on average. Adaptive ordering saved another 0.16. These are calculated costs for uniform withdrawal. The study did not measure willingness to supply judgments.

Use the [offline explorer](downloads/evaluation.html) to change the task, reader, intervention and label budget. On [719 returning customer accounts](evidence/README.md#returning-customers-observed-dates) the manager identified 94.51% of later decisions, up from 76.98% when waiting for one policy. Predicting the order quantity remained difficult. Full-feedback accuracy was 25.42% versus 25.62% for a product-frequency rule. That difference was inconclusive. The [chronological study](docs/retail.md) uses recorded purchases and simulated requests and withdrawals. The [primary analysis](evidence/README.md) describes the differences in sampling, evidence and evaluation.

The [evidence tables](evidence/README.md) include losses and ties, uncertainty, wrong answers, abstention, time and storage. The [earlier pilot](pilot/README.md) covers supervised initialization, state-conditioned policy optimization, failure-guided retraining, and partial reconstructions of self-improving memory baselines. Selective migration preserved more answers than rebuilding after originals expired. With equal access to the retained extractions, the accuracy gap vanished. Its [SDK](docs/service.md) and `memhelix demo --step` remain available. The two databases use separate formats.

## Verify a deletion from a clean checkout

```sh
python -m unittest tests.evolution.test_service.Deployment.test_deleted_absent_after_migration_restart_and_rollback -v
python -m unittest tests.evolution.test_representation -v
python -m unittest discover -v
python -m study.check
python -m study.retail_report
```

The first regression removes a source, a derived document, a pending request and two lessons. It checks a second connection, closes and reopens the database and repeats reconstruction and rollback. The second checks that a learned phrase index really appeared and disappeared. The [restart test](tests/evolution/test_restart.py) stops a worker before and after the database commit and checks recovery from both states. A separate [manuscript lifecycle test](tests/test_manuscript.py) ingests this release’s PDF and removes its derived image, receipt and training example. [Download the release artifacts](downloads/README.md) for offline use.

## Limits and license

This research preview uses fixed, finite programs. Text values are literal spans. The image adapter measures a palette color and the PDF adapter reads selectable text. No external action executes. Withdrawal depends on declared provenance. It does not erase past clients, independent copies or backups. The version 0.1 SDK's historical version constant is preserved in the pilot's verified files. Use `importlib.metadata.version("memhelix")` for the installed package version.

The code is [MIT licensed](LICENSE). See [NOTICE](NOTICE) for dataset attribution and the CC BY-SA 4.0 numerical release. No benchmark corpus, external model file or private history is bundled.
