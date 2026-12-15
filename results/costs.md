# Measured costs

Training and scoring ran locally on a shared ARM64 host. CPU time counts process execution. Worker minutes sum elapsed durations and overlap across workers. Peak RSS is a process high-water mark. Worker contention makes these clocks unsuitable for capacity planning. The service calls below use actual on-disk SQLite stores. No paid API calls or billed accelerator jobs were used. Electricity and machine purchase costs were not metered.

## Public reconstruction

Total preparation and fitting across the workers used 136.88 CPU s and 86.79 summed worker min. Peak process RSS was 76.5 MiB.

| Block | Runs | Updates | Head steps | Zero gradients | CPU s | Wall s |
|---|---:|---:|---:|---:|---:|---:|
| E0 | 5 | 100 | 0 | 0 | 11.039 | 384.38 |
| bm25 | 5 | 0 | 0 | 0 | 0.003 | 0.01 |
| direct0 | 5 | 100 | 0 | 0 | 12.171 | 479.16 |
| direct1 | 5 | 50 | 0 | 0 | 7.213 | 290.28 |
| direct2 | 5 | 50 | 0 | 0 | 7.591 | 302.26 |
| direct3 | 5 | 50 | 0 | 0 | 7.771 | 308.19 |
| direct4 | 5 | 50 | 0 | 0 | 8.369 | 320.83 |
| env | 5 | 0 | 0 | 0 | 0.089 | 1.67 |
| fixed1 | 5 | 50 | 0 | 0 | 5.960 | 203.99 |
| fixed2 | 5 | 50 | 0 | 0 | 6.528 | 251.62 |
| fixed3 | 5 | 50 | 0 | 0 | 6.814 | 302.68 |
| fixed4 | 5 | 50 | 0 | 0 | 6.552 | 239.78 |
| path_E2 | 2 | 20 | 0 | 0 | 2.781 | 110.09 |
| path_E3 | 5 | 50 | 0 | 0 | 6.787 | 253.49 |
| path_E4 | 5 | 50 | 0 | 0 | 7.818 | 314.06 |
| raw | 5 | 0 | 0 | 0 | 0.003 | 0.00 |
| trial_E1 | 5 | 50 | 0 | 0 | 8.970 | 322.87 |
| trial_E2 | 5 | 50 | 0 | 0 | 8.952 | 317.67 |
| trial_E3 | 5 | 50 | 0 | 0 | 8.809 | 317.72 |
| trial_E4 | 5 | 50 | 0 | 0 | 9.947 | 410.46 |
| warm | 5 | 1280 | 0 | 0 | 1.635 | 56.01 |

| Work count | Total |
|---|---:|
| active | 3,680 |
| add_actions | 456,248 |
| counterfactual_histories | 0 |
| gate_histories | 120 |
| groups | 3,680 |
| guard_checks | 20 |
| head_updates | 0 |
| nonzero_credit | 186,205 |
| rejected_block_updates | 160 |
| rejected_head_updates | 0 |
| replay_questions | 385,632 |
| replays | 79,360 |
| reward_questions | 142,216 |
| rollouts | 29,440 |
| sft_updates | 1,280 |
| teacher_turns | 4,990 |
| update_actions | 0 |
| updates | 2,200 |

## Generated service task

Total preparation and fitting across the workers used 198.77 CPU s and 136.76 summed worker min. Peak process RSS was 68.0 MiB.

| Block | Runs | Updates | Head steps | Zero gradients | CPU s | Wall s |
|---|---:|---:|---:|---:|---:|---:|
| E0 | 5 | 100 | 40 | 0 | 4.937 | 194.79 |
| all-1 | 5 | 50 | 40 | 0 | 6.857 | 290.15 |
| all-2 | 5 | 50 | 40 | 0 | 6.507 | 287.56 |
| all-3 | 5 | 50 | 40 | 0 | 6.105 | 256.73 |
| all-4 | 5 | 50 | 40 | 0 | 6.217 | 270.64 |
| bm25 | 5 | 0 | 0 | 0 | 0.004 | 0.01 |
| env | 5 | 0 | 0 | 0 | 0.094 | 1.61 |
| fixed-1 | 5 | 50 | 40 | 0 | 5.292 | 222.41 |
| fixed-2 | 5 | 50 | 40 | 0 | 5.213 | 229.25 |
| fixed-3 | 5 | 50 | 40 | 0 | 5.513 | 250.91 |
| fixed-4 | 5 | 50 | 40 | 0 | 5.528 | 254.86 |
| fixed_proposer-1 | 5 | 50 | 40 | 0 | 5.187 | 210.57 |
| fixed_proposer-2 | 5 | 50 | 40 | 4 | 4.604 | 186.25 |
| fixed_proposer-3 | 5 | 50 | 40 | 4 | 4.562 | 176.11 |
| fixed_proposer-4 | 5 | 50 | 40 | 0 | 4.571 | 168.97 |
| full_alias | 5 | 0 | 0 | 0 | 0.005 | 0.06 |
| heuristic | 5 | 0 | 0 | 0 | 0.004 | 0.01 |
| memevolve | 5 | 0 | 0 | 0 | 11.681 | 476.55 |
| memrsi-1 | 5 | 50 | 40 | 0 | 5.618 | 229.92 |
| memrsi-2 | 5 | 50 | 40 | 0 | 5.605 | 226.48 |
| memrsi-3 | 5 | 50 | 40 | 0 | 5.956 | 241.94 |
| memrsi-4 | 5 | 50 | 40 | 0 | 5.779 | 238.39 |
| once-1 | 5 | 50 | 40 | 0 | 3.822 | 143.81 |
| once-2 | 5 | 50 | 40 | 2 | 3.556 | 149.73 |
| once-3 | 5 | 50 | 40 | 8 | 3.645 | 153.41 |
| once-4 | 5 | 50 | 40 | 0 | 4.850 | 190.20 |
| raw | 5 | 0 | 0 | 0 | 0.004 | 0.01 |
| recursive-1 | 5 | 50 | 40 | 0 | 5.419 | 222.14 |
| recursive-2 | 5 | 50 | 40 | 4 | 4.916 | 214.26 |
| recursive-3 | 5 | 50 | 40 | 6 | 4.684 | 188.92 |
| recursive-4 | 5 | 50 | 40 | 2 | 4.691 | 187.35 |
| reglos | 5 | 0 | 0 | 0 | 17.827 | 799.38 |
| warm | 5 | 1280 | 0 | 0 | 1.726 | 54.31 |

| Work count | Total |
|---|---:|
| active | 2,118 |
| add_actions | 197,792 |
| counterfactual_histories | 4,280 |
| critic_histories | 320 |
| gate_histories | 2,320 |
| groups | 5,200 |
| guard_checks | 145 |
| head_updates | 1,000 |
| nonzero_credit | 79,931 |
| rejected_block_updates | 900 |
| rejected_head_updates | 720 |
| replay_questions | 323,536 |
| replays | 56,024 |
| report_histories | 360 |
| reward_questions | 239,392 |
| rollouts | 41,600 |
| search_histories | 960 |
| sft_updates | 1,280 |
| teacher_turns | 4,990 |
| update_actions | 0 |
| updates | 2,580 |

| Measured counterfactual writes | Number |
|---|---:|
| four_support_chat | 6400 |
| four_support_document | 6400 |
| four_support_image | 6400 |
| four_support_task | 6400 |
| support_chat | 6400 |
| support_document | 6400 |
| support_image | 6400 |
| support_outcome | 4824 |
| support_task | 6400 |

Group and question counts include rejected trials. The training ledger includes actual work shared between the public unconditional and gated paths only once. Diagnostic counterfactual history counts include the baseline. Guard checks count calls, each covering several database operations. Fitting the two frozen readers is separate, with timings in [the reader receipt](readers.json).

## Evaluation compute

Bank construction is timed per requested seed and policy. Identical plans, recipes and rules reuse outputs within one history. A unique ranking feeds both readers. Cache reuse reduces offline work. Do not infer per-arm latency from these clocks. Setup times include verification and input loading. History clocks include input generation where applicable. Writing result archives and analysis are outside the measurement.

| Part | Executions | Cache hits | Setup CPU s | History CPU s | Worker min | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| gallery | 172 | 308 | 0.29 | 11.41 | 8.92 | 56.9 |
| locomo | 334 | 386 | 0.29 | 72.98 | 63.90 | 56.9 |
| migration | 1920 | 0 | 0.89 | 888.53 | 580.75 | 59.2 |
| online | 480 | 0 | 0.25 | 1.65 | 1.21 | 59.1 |
| service | 2540 | 7060 | 0.22 | 37.11 | 28.33 | 59.1 |
| shift | 1912 | 5288 | 0.30 | 35.87 | 35.73 | 59.1 |

For retrieval tasks an execution is one reader on a unique projected history. For online and migration tests it is one complete arm-history-seed run. The summary also records shared ranking counts and read times.

## Migration and serving

All times below are milliseconds. Ingestion and suffix clocks include fixture extraction, inserts and validity operations. The switch column includes transaction and projection overhead. Read latency covers retrieval, extractive answering and the returned citation, excluding network transport. Each arm uses its own database.

| Arm | Ingest | Suffix | Switch | p95 | CPU | Rollback | Read | p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| complete/old | 1390.30 | 1713.62 | -- | -- | -- | 49.21 | 2.63 | 385.16 |
| complete/rebuild | 1325.22 | 1936.01 | 1088.31 | 2952.44 | 27.85 | 275.43 | 3.63 | 413.86 |
| complete/selective | 1441.24 | 2029.06 | 52.85 | 1162.88 | 9.86 | 144.83 | 3.75 | 420.55 |
| missing/old | 1359.47 | 1833.52 | -- | -- | -- | 69.28 | 2.52 | 379.12 |
| missing/rebuild | 1257.76 | 1721.64 | 256.45 | 1327.55 | 12.07 | 305.06 | 2.80 | 386.27 |
| missing/selective | 1371.57 | 1769.62 | 95.04 | 1143.99 | 9.72 | 208.38 | 4.38 | 423.72 |

Medians unless marked p95. The retain arm did not switch. The rollback control recompiled the old policy in all arms.

| Arm and stage | Raw B | Extracted B | Postings B | Model B | File B |
|---|---:|---:|---:|---:|---:|
| complete/old / before | 10348 | 2437 | 5572 | 15314 | 135168 |
| complete/old / after | 10348 | 2437 | 5572 | 15314 | 135168 |
| complete/old / final | 20878 | 4796 | 11329 | 15314 | 175923 |
| complete/rebuild / before | 10348 | 2437 | 5572 | 15314 | 135168 |
| complete/rebuild / after | 10348 | 2437 | 6709 | 30629 | 156634 |
| complete/rebuild / final | 20878 | 4796 | 13680 | 30629 | 202368 |
| complete/selective / before | 10348 | 2437 | 5572 | 15314 | 135168 |
| complete/selective / after | 10348 | 2437 | 6709 | 30629 | 156646 |
| complete/selective / final | 20878 | 4796 | 13680 | 30629 | 202163 |
| missing/old / before | 1844 | 2437 | 5572 | 15314 | 135168 |
| missing/old / after | 1844 | 2437 | 5572 | 15314 | 135168 |
| missing/old / final | 12374 | 4796 | 11329 | 15314 | 175923 |
| missing/rebuild / before | 1844 | 2437 | 5572 | 15314 | 135168 |
| missing/rebuild / after | 1844 | 2437 | 4152 | 30629 | 155546 |
| missing/rebuild / final | 12374 | 4796 | 11123 | 30629 | 187827 |
| missing/selective / before | 1844 | 2437 | 5572 | 15314 | 135168 |
| missing/selective / after | 1844 | 2437 | 6709 | 30629 | 156608 |
| missing/selective / final | 12374 | 4796 | 13680 | 30629 | 202112 |

Mean bytes. Postings count the logical term and source-ID payload. The SQLite file includes all tables, retirement entries, indexes, unused pages and revision records. File size and logical payloads are different accounting bases. The in-memory study also includes key and text byte proxies, word counts and served excerpt sizes in the full summary. Preliminary interrupted runs, packaging, setup of external software and authoring the paper are excluded.

## Additional checks

Measured separately from the main runs. These figures include the local input preparation within each check.

| Check | CPU s | Elapsed s | Peak MiB |
|---|---:|---:|---:|
| [Sampled credit comparison](router-check.json) | 0.63 | 23.34 | 59.4 |
| [Teacher executor and all omissions](teacher-replay.json) | 7.01 | 213.13 | 74.4 |
| [Selected policy replay](replay.json) | 5.35 | 309.13 | 69.1 |
| [Task lookup](receipt-check.json) | 2.14 | 30.71 | 53.5 |

## Separate repeat and equal-evidence control

Worker seconds are summed over the workers, including periods of overlap. The training repeat counts gallery, service and replay-control jobs. The reindex experiment includes setup and all checks on the disposable stores.

| Run | CPU s | Worker s | Peak MiB |
|---|---:|---:|---:|
| Full retraining | 279.82 | 9563.37 | 90.3 |
| Full reindex | 121.30 | 2819.42 | 66.6 |

| Full reindex | Median ms | p95 ms |
|---|---:|---:|
| Clear, check and rewrite | 5.01 | 487.39 |
| Clear, check and rewrite CPU | 3.52 | 6.10 |
| Both projections, comparison and commit | 70.15 | 1023.34 |
| Later answer | 2.16 | 269.70 |

Mean final file size was 197.3 KiB. The selective dry run may warm the full plan. The switch timings include both paths and cannot measure a relative speedup. The extra controls are excluded from the main training and evaluation totals.
