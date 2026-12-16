# Which decisions survive a withdrawal?

[Open the offline results explorer](../downloads/evaluation.html) after downloading it. It reconstructs charts, counts, paired accuracy differences and the seed ranges from the tables here, without network requests. The [nine-step example](../downloads/decisions.html) follows one generated order through an actual database. Under **Paired checks**, adjust the credit for a correct decline to see where the preferred policy changes. Both downloads work independently of the corpora.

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

* Dialogue accuracy increased by 6.45 points with full feedback. The prior achieved 3,110 correct nonempty values and 1,240 correct declines. Adaptation achieved 2,806 and 2,060. Useful recall fell 5.37 points [−6.92, −3.69] on 5,660 nonempty targets. On orders it rose 15.72 points [12.42, 19.23]. These [secondary contrasts](diagnostics.csv) use the original paired histories and seeds.
* The full-feedback accuracy difference from the prior included zero on both intent tasks. The difference between sequential revision and a single ungated pooled fit included zero on all four tasks. This comparison also changes the update schedule. A single global learned program scored 62.5% on dialogue slots versus 60.8% for sequential revision. A ridge regression control scored 71.1% on orders versus 69.6% for sequential revision.
* On orders the four-judgment terminal heuristic raised identification from 57.3% to 88.2%. The one-step policy reached 91.2%. An audit buys information about the replay. It cannot correct an inherently bad decision rule.
* On 1,764 pending requests at seed 11 under uniform withdrawal, 238 were disputed. The structural planner proved the optimal worst-case cost on 234. It proved a strict saving over a fixed questionnaire on just 32, all in dialogue or orders. The 63 versus six construction uses a growing program library. It is a worst case.
* The unchanged Qwen3-0.6B reader processed 588 prespecified requests and 76 separate cases enriched for differing evidence lists. The main 588 included 512 identified and 300 correct partial-feedback outcomes. This is constrained selection from a shortlist. The second stratum is excluded from the main estimate. A [second decoder build](reader-repeat.json) repeated 32 calls on 19 requests, including three enriched ones. All option counts, choices, prompt token counts and scores matched. This is a software check of four histories, with no extra test credit.
* A [matched reader comparison](reader-pairs.csv) kept the policy, routing state, lists and later requests fixed on those same 588 items. Under full feedback Qwen scored 20.7 points lower than the top reader on banking, 26.9 lower on dialogue and 18.0 lower on orders. The CLINC difference of +0.6 included zero in its paired interval. All four intervals for the change in adaptation gain included zero. These secondary checks use cluster resampling at seed 11.
* The 147 histories share five different orderings each. Intervals use 5,000 paired draws over order seeds and clusters. The independent clusters are ten CLINC and seven banking groups, 40 dialogue histories or 32 simulated teams. Language-reader intervals resample only clusters. The intent corpora lack real user IDs. Within-dialogue order is observed and cross-dialogue order is simulated. The estimates apply to this design.

## Returning customers, observed dates

The [chronological follow-up](../docs/retail.md) uses [Online Retail II](https://doi.org/10.24432/C5CG6D) after the primary study. The dates, purchase quantities and account IDs are observed. Requests, feedback delays, missing labels and withdrawals are simulated. The [adapter and analysis](https://github.com/nazeeh111/MemHelix/commit/07fa95c8bba683a1a69723b7638b2a7652cf6355) were fixed before adaptation. A [second lock](https://github.com/nazeeh111/MemHelix/commit/d0dc7a6fa9937f471bb45da84ace0ea43250af30) covered all earlier controllers and 2,365 day withdrawals before the scoring process accessed later orders.

Of 785 eligible accounts, 719 returned for 19,975 later product requests on 1,995 account-days. We average within each account and then across accounts. The intervals resample the 719 accounts as units. The manager was asked to suggest the eventual daily quantity of an item already selected. No purchase was executed.

| Account-weighted measure | Estimate | 95% interval |
|---|---:|---:|
| Wait for a unique policy | 76.98% | 74.56–79.37% |
| Identify the request | 94.51% | 93.71–95.27% |
| Paired identification gain | +17.53 points | +15.68 to +19.39 |
| Full-feedback accuracy | 25.42% | 24.33–26.50% |
| Partial-feedback accuracy | 24.21% | 23.10–25.29% |
| Full feedback minus product mode | −0.20 points | −0.90 to +0.55 |
| Citation-only policy disagreement | 3.92% | 3.06–4.85% |
| Citation-only action disagreement | 0.79% | 0.57–1.02% |

The 61,233 decisions across withdrawals include repeated products and reused requests. The pooled count of identified actions was 56,439. None contradicted the full-information reference. **40,866 of the identified actions were wrong on the task.** These pooled counts give larger histories more weight. Dividing them will not recover the account-weighted rates in the table.

Retention depends on the denominator. Starting with previously correct full-information decisions whose quantity still appeared somewhere yields 76.98% retained. Starting with previously identified and correct decisions gives 80.38%. Requiring surviving evidence for the same product and quantity gives 98.92%, but only 8.38% of requests qualify. A quantity mentioned for another product is weak evidence. The absolute accuracy and the product-mode comparison show the limit of the certificate.

[Calendar estimates](retail.csv) · [Measured costs and counts](retail.json) · [Registration](retail-freeze.json) · [Training lock](retail-training.json) · [Fitted policies](retail-adapt.json.gz) · [Later counts](retail-score.json.gz)

## Isolating the validation rule

The [matched comparison](../docs/validation-control.md) asks what happens when approval is automatic. Compare like with like. In the sequential pair, both learners use cumulative fit rewards with the two-edit limit at every round. Each starts the next proposal from its own current policy. In the pooled pair, both produce the same unrestricted candidate, then only one tests it. This analysis followed the primary and dated studies. The [primary policies](https://github.com/nazeeh111/MemHelix/commit/40608534864de50a399c6a15b9afb9457a55d82c) and [dated policies](https://github.com/nazeeh111/MemHelix/commit/83f6b1dc0c89c7105151265105c28e45b5e44411) were fixed before each additional scoring run. The held-out requests are the same ones already evaluated.

| Task | Sequential accuracy change [95%] | Policies changed | Actions changed | Pooled accuracy change [95%] |
|---|---:|---:|---:|---:|
| CLINC150 | +0.39 [−0.05, +0.88] | 49.5% | 1.76% | +0.34 [−0.05, +0.76] |
| BANKING77 | +0.40 [−0.36, +0.96] | 48.6% | 2.77% | +0.26 [−0.43, +0.80] |
| Dialogue slots | −0.06 [−0.69, +0.60] | 14.5% | 3.46% | −0.57 [−1.80, +0.89] |
| Generated orders | −0.20 [−1.38, +0.64] | 47.5% | 5.95% | −0.88 [−2.09, −0.09] |
| Returning customers | −0.03 [−0.18, +0.11] | 32.0% | 5.03% | 0.00 [−0.14, +0.15] |

Each change is tested minus automatic accuracy in percentage points. The two middle columns are disagreements within the sequential comparison. All rows use the top reader. Across the first four tasks, sequential validation changed 289 of 735 policies and 993 of 29,400 later decisions. The net difference was 41 additional correct decisions. None of the sequential estimates excluded zero. The pooled comparison lost accuracy on generated orders. These are exploratory intervals with no multiplicity adjustment.

The returning-customer row gives each returning account equal weight. Pooling the 61,233 repeated decisions instead gives a small positive difference of eight correct decisions. The sign change illustrates the importance of specifying the sampling unit. Neither estimate establishes a material benefit from the validation gate.

[Paired estimates](gate.csv) · [Primary policy paths](gate-primary-fit.json.gz) · [Primary scores](gate-primary-score.json.gz) · [Dated policy paths](gate-dated-fit.json.gz) · [Dated scores](gate-dated-score.json.gz)

## Sharing judgments across requests

In the [queue analysis](../docs/batch.md), one history contains twelve pending requests. Each can be answered independently using its own list of necessary labels. Alternatively, the manager can collect the union of those lists, or ask each next question adaptively. Cost is worst-case label count per history. The comparisons use earlier records and pending requests at seed 11 after the registered structural results were known.

| Withdrawal | Disputed queues / 147 | Separate fixed lists | Shared fixed lists | Optimal adaptive | Queues with an adaptive saving |
|---|---:|---:|---:|---:|---:|
| Random | 53 | 4,262 | 712 | 684 | 8 |
| Influential | 51 | 3,965 | 693 | 661 | 9 |
| Uncited | 52 | 4,007 | 685 | 662 | 8 |

Separate lists count a judgment again when another request needs it. A service that already caches labels gets this first saving automatically. Under random withdrawal, 42 histories had at least one shared judgment. Adaptive ordering saved a further 28 questions across 147 histories. These are calculated costs on the frozen live evidence. Actual user response times and willingness to answer were unobserved.

An additional [polynomial degree bound](../docs/spectrum.md) closed the four individual intervals left open by the original proof. They all came from the same generated history. A separate [exhaustive check](../study/parity.py) replays all 524,288 assignments on a binary restriction and verifies that those requests require 19 questions in the worst case. The [witnesses](parity.json) also cover the two previously unresolved controllers and two queues. The method proved optimality of the existing plan on these cases. It did not make the plan shorter.

[Queue records](batch.json.gz) · [Counts](batch.csv) · [Seed-11 intervals](queue.csv) · [Repeat run](batch-repeat.json) · [Order sensitivity](../docs/queue-robustness.md)

### Robustness to the order of earlier sessions

The [additional order analysis](../docs/queue-robustness.md) reuses the same 147 histories under the four remaining permutations. Across those permutations, 2,769 individual requests, 670 queues and 891 controllers were disputed across the three interventions. The earlier certificate left 13, six and nine intervals open, respectively. The degree refinement closed all 28. No first-question search was needed.

Combining all five orderings gives 3,448 disputed requests, 826 disputed queues and 1,116 disputed controllers across interventions. The final lower and upper bounds coincided on every one. Under random withdrawal the 735 queues contained 20,809 entries across separate fixed questionnaires. Sharing reduced that to 3,636 distinct questions within queues, a difference of 23.36 per queue [17.55, 29.44]. Adaptive ordering reduced the combined worst-case cost to 3,518, another 0.16 per queue [0.07, 0.28]. There was a strict adaptive saving on 42 of 282 disputed queues. The intervals jointly resample order seeds and the original history clusters. These figures describe repeated permutations of the same histories. The procedure does not guarantee an exact answer on an arbitrary new graph.

[Numerical witnesses](restrictions.json) provide a second check of all 36 newly closed intervals. Eleven restrictions on the allowed replies suffice because some targets share a witness. In ten cases replies selected along a longest path worked. In generated order history 2 at seed 71, that shortcut gave a zero signed count for every output. The [alternative procedure](../study/cubes.py) restricted one judgment at a time while preserving degree. The resulting 25-bit restriction gave an imbalance of 15 for one policy. The full verifier used 3,651 local transitions to count 608,734,360 assignments across the eleven cases. These are mathematical completions of missing judgments, never additional users or test outcomes.

[Four further permutations](batch-orders.json.gz) · [Counts and paired intervals](queue-orders.csv) · [Implementation](../study/order_report.py)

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
| [Matched requests](reader-pairs.json.gz) · [Reader comparison](reader-pairs.csv) · [Decision breakdown](diagnostics.csv) | Secondary contrasts on the original policies and held-out items |
| [Controllers](controllers.csv) · [Acquisition](acquisition.csv) | Reachability, interventions, learning, repair workload and whole-policy audit budgets |
| [Pending requests](pending.csv) · [Cost bounds](structure.csv) · [Tree family](tree.json) | Targeted audits, fallback, measured versus guaranteed cost and exhaustive path checks |
| [Cost report](costs.md) · [Host costs](phases.json) · [Detailed costs](resources.csv) | Training, repair, projection, inference, serving, memory and raw counters |
| [On-disk profile](profile.json) · [Earlier concurrent profile](profile-concurrent.json) | 32, 128 and 512 synthetic sources, 256 SDK queries per size, correction, withdrawal, rollback and reopening |

Times are host measurements. CPU and wall time differ substantially under contention. Worker phases overlap. The primary program used local CPU inference with 930 distinct model calls and 68,281 prompt tokens. No paid inference was used. The shared starting ledger copy is excluded from isolated repair times and included in end-to-end jobs. Size columns distinguish logical serialized bytes, Python object estimates, database pages and process peaks. These categories overlap. A missing rate denotes an empty denominator.

```sh
python -m study.check
python -m study.report --check
python -m study.replay studio --history 3 --seed 11 --score
```

Run these from the repository root. The first two need only the distributed files and installed dependencies. The third re-executes training, interventions and held-out evaluation for one generated history. See the [reproduction guide](../docs/run.md) for full training, native reader setup and artifact verification.

## Comparing exact explanations

The [rank compiler](../docs/canonical.md) was developed after the primary study. The following checks use generated examples and pre-evaluation training histories. None use the later evaluation outcomes to change a learned policy.

| Comparison | Paired replay | Ordered decision diagram | Rank compiler |
|---|---:|---:|---:|
| Median per policy, 147 training histories | 0.672 ms | **0.560 ms** | 0.727 ms |
| Median per disputed request, 53 histories | 0.979 ms | **0.884 ms** | 1.248 ms |
| 128 shared missing judgments | 1,758.22 ms | 60.88 ms | **3.17 ms** |
| Same width with a common conjunction | 853.33 ms | **4.02 ms** | 4.40 ms |
| Depth-seven constructed tree | Pair cap exceeded | **381.08 ms** | 401.84 ms |

Times are CPU milliseconds. The tree has 128 arms and only two effective replies per split. The shared and conjunction examples have three arms. These are stress tests of different forms of uncertainty. The rank compiler changes the cost of finding the essential judgments. It leaves the questionnaire and issued decisions unchanged. The general diagram was faster at ordinary study sizes.

In the primary random-withdrawal data, 15,759 validation judgments remained unknown. A prediction changed on a reachable comparison for 5,102 of them. Filtering to variable votes on unresolved gates with more than one achievable final output left 3,903. The exact fixed questionnaires for the full policies needed 3,888. The final common-suffix test therefore removed just 15 additional questions. Its larger contribution in this setting is a pair of verifiable histories explaining each remaining dependency.

Read the [constructed comparisons](compiler-synthetic.json.gz), [training-history comparisons](compiler-training.json.gz) and [independent truth-table counts](compiler-check.json). The extended test evaluated 9,126 gates on three coordinates with three legal replies each. They induced 5,418 distinct Boolean functions. Across 500 generated histories, direct retraining validated 742 witness pairs. The associated [test code](../tests/check_compiler.py) can be run with `python -m tests.check_compiler`. See the [experiment note](../docs/canonical.md) for counterexamples and the adjustments to the first timing prototype.
