# Which decisions survive a withdrawal?

[Open the offline results explorer](../downloads/evaluation.html) after downloading it. It reconstructs charts and counts from the tables here, without network requests. The [nine-step example](../downloads/decisions.html) follows one generated order through an actual database. Both downloads work independently of the corpora.

## What was learned

At each validation gate an earlier request may only say that a particular action failed. Different completions can yield different final policies. A later answer is **identified** when all compatible policies select the same value, including a unanimous decline. If the policies disagree, the decision remains unresolved. An incorrect identified answer is a task error. A disagreement with full retraining would be a separate implementation failure.

| Task | Wait for one policy | Identify this answer | Paired gain in points [95%] | Accuracy with partial feedback | Accuracy with full feedback |
|---|---:|---:|---:|---:|---:|
| CLINC150 | 65.0% | 98.2% | 33.1 [22.8, 43.6] | 77.5% | 78.1% |
| BANKING77 | 54.9% | 97.4% | 42.6 [27.7, 56.5] | 79.5% | 80.5% |
| Dialogue slots | 54.0% | 88.3% | 34.3 [25.6, 42.9] | 54.7% | 60.8% |
| Generated orders | 8.8% | 57.3% | 48.5 [42.2, 54.6] | 44.2% | 69.6% |

These are the prespecified top-reader comparisons under uniform withdrawal with zero extra judgments. Gains use unrounded values. Of 29,400 decisions, 25,397 were identified versus 13,920 when waiting for a unique policy. **6,434 identified decisions were wrong about the task**, including 5,527 wrong emitted values. The partial-feedback procedure retained 17,219 of 18,940 nonempty values that the pre-withdrawal full-feedback manager answered correctly and that remained in eligible evidence. The output space forces nonempty answers to have a live source. A surviving mention can still be irrelevant or outdated.

Under random withdrawal, repairing only logged citations yielded a different terminal policy from full-feedback retraining in 131 of 735 runs. Even refreshing the previously tested programs and routing features missed six. Withdrawing only influential sources never returned by the logger changed the reference policy in 158 of 730 nonempty interventions. The full query cache, time suffix and list-specific repair each agreed with fresh reconstruction on all 2,205 interventions. Across both deterministic readers and all three interventions, none of the 153,821 identified zero-budget decisions disagreed with the reference. Those decisions reuse the same 5,880 later questions.

## Limits and null results

* Full-feedback adaptation improved on the starting policy for dialogue slots and controlled orders. Its paired difference from the prior included zero on both intent tasks. A single global learned program scored 62.5% on dialogue slots versus 60.8% for sequential revision. A ridge regression control scored 71.1% on orders versus 69.6% for sequential revision.
* On orders the four-judgment terminal heuristic raised identification from 57.3% to 88.2%. The one-step policy reached 91.2%. An audit buys information about the replay. It cannot correct an inherently bad decision rule.
* On 1,764 pending requests at seed 11 under uniform withdrawal, 238 were disputed. The structural planner proved the optimal worst-case cost on 234. It proved a strict saving over a fixed questionnaire on just 32, all in dialogue or orders. The 63 versus six construction uses a growing program library. It is a worst case.
* The unchanged Qwen3-0.6B reader processed 588 prespecified requests and 76 separate cases enriched for differing evidence lists. The main 588 included 512 identified and 300 correct partial-feedback outcomes. This is constrained selection from a shortlist. The second stratum is excluded from the main estimate.
* The 147 histories share five different orderings each. Intervals use 5,000 paired draws over order seeds and clusters. The independent clusters are ten CLINC and seven banking groups, 40 dialogue histories or 32 simulated teams. Language-reader intervals resample only clusters. The intent corpora lack real user IDs. Within-dialogue order is observed and cross-dialogue order is simulated. The estimates apply to this design.

## Audit trail

The [primary registration](https://github.com/nazeeh111/MemHelix/commit/dcbbe23d7c1a604304ef299bd2f0a114735f75c5) preceded adaptation. The [structural analysis](https://github.com/nazeeh111/MemHelix/commit/693d62cdc4cf02630a8c527429750e1b57451c12) followed the constructed family during fitting. The [complete pre-evaluation lock](https://github.com/nazeeh111/MemHelix/commit/ca0cc74a02fd8500182b4daa0b626efb6b8e1cb0) preceded both scoring processes. These are public datasets with a procedural holdout. The separate [pilot experiments](../results/README.md) used different tasks and training methods.

| Record | What to check |
|---|---|
| [Protocol](../docs/study.md) · [Replay](../docs/replay.md) · [Budget proof](../docs/questionnaires.md) | Assumptions, controls, endpoints and limitations |
| [Primary hashes](freeze.json) · [Supplement hashes](structure-freeze.json) | Registered files, readers and input versions |
| [Starting weights](../memhelix/evolution/prior.json) · [Fit time](initialization.json) | 72 supervised weights on 2,592 examples |
| [Adaptation](adapt.json.gz) · [Budget study](structure.json.gz) · [Training receipt](training.json) | Controllers, acquisition choices, proofs, runtime and checksums |
| [Two readers](score.json.gz) · [Language reader](reader.json.gz) · [Verification](verification.json) | Outcome counts, frozen parent digests and transfer calls |
| [Actions](actions.csv) · [Paired comparisons](paired.csv) | Accuracy, identification, retention, unsupported recall, declines, intervals, seed ranges and denominators |
| [Controllers](controllers.csv) · [Acquisition](acquisition.csv) | Reachability, interventions, learning, repair workload and whole-policy audit budgets |
| [Pending requests](pending.csv) · [Cost bounds](structure.csv) · [Tree family](tree.json) | Targeted audits, fallback, measured versus guaranteed cost and exhaustive path checks |
| [Host costs](phases.json) · [Detailed costs](resources.csv) | Training, repair, projection, inference, serving, memory and raw counters |
| [On-disk profile](profile.json) · [Earlier concurrent profile](profile-concurrent.json) | 32, 128 and 512 synthetic sources, 256 SDK queries per size, correction, withdrawal, rollback and reopening |

Times are host measurements. CPU and wall time differ substantially under contention. Worker phases overlap. The primary program used local CPU inference with 930 distinct model calls and 68,281 prompt tokens. No paid inference was used. The shared starting ledger copy is excluded from isolated repair times and included in end-to-end jobs. Size columns distinguish logical serialized bytes, Python object estimates, database pages and process peaks. These categories overlap. A missing rate denotes an empty denominator.

```sh
python -m study.check
python -m study.report --check
python -m study.replay studio --history 3 --seed 11 --score
```

Run these from the repository root. The first two need only the distributed files and installed dependencies. The third re-executes training, interventions and held-out evaluation for one generated history. See the [reproduction guide](../docs/run.md) for full training, native reader setup and artifact verification.
