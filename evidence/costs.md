# What did it cost?

All reported model inference ran locally on CPU. There were no paid model requests. These are execution measurements, with no estimate for energy, hardware purchase, rental or human labeling. The [original write-policy pilot](../results/costs.md) has its own accounting.

## End-to-end measurements

| Phase | Workers | CPU s | Elapsed s | Peak process MiB |
|---|---:|---:|---:|---:|
| Supervised prior | 1 | 1.41 | 47.8 | — |
| Adapt, repair and ablate | 4 | 671.99 | 5,455.3 | 165.0 |
| Audit budgets | 1 | 32.41 | 946.8 | — |
| Two deterministic readers | 2 | 286.89 | 2,779.5 | 328.6 |
| Frozen language reader | 3 | 1,142.16 | 3,113.1 | 642.1 |
| Compiler, generated | 1 | 15.44 | 853.6 | 111.6 |
| Compiler, training histories | 1 | 32.43 | 1,366.6 | 179.2 |
| Chronological fitting | 3 | 290.24 | 5,296.9 | 276.5 |
| Chronological decisions | 3 | 273.13 | 6,883.1 | 295.2 |
| Second decoder build, inference | 1 | 67.82 | 2,087.0 | 703.2 |
| Matched reader check, replay | 1 | 19.89 | 810.1 | 190.8 |
| Validation control, four tasks, fit | 2 | 99.46 | 2,842.5 | 149.2 |
| Validation control, four tasks, score | 2 | 31.47 | 724.6 | 146.5 |
| Validation control, dated orders, fit | 2 | 115.20 | 3,892.3 | 293.3 |
| Validation control, dated orders, score | 2 | 97.37 | 1,753.5 | 344.4 |
| Joint audit, all targets | 1 | 28.36 | 354.7 | 123.0 |
| Joint audit, earlier pass | 1 | 30.73 | 490.0 | 155.6 |
| Joint audit, extra orders | 2 | 94.74 | 495.5 | 271.2 |
| Exhaustive parity witnesses | 1 | 0.34 | 4.9 | 88.5 |
| All binary restrictions | 1 | 7.00 | 46.5 | 207.2 |

CPU includes recorded worker jobs, coordination and separately timed decoder calls and load. Elapsed time measures a phase, including waits. Phases ran concurrently. A process peak is the largest reported resident set of any single measured process. A dash means unmeasured. Build time, downloading, exploratory runs, document production, repeated smoke tests and statistical post-processing are outside these phase meters.

The main language-reader phase made 930 forward calls on 68,281 prompt tokens. Decoder inference used 1,117.0 CPU seconds. The [rebuild check](reader-repeat.json) used 32 additional calls on 2,315 tokens. The [matched subset](reader-pairs.csv) reused those original reader decisions and recomputed deterministic predictions. The [validation ablation](../docs/validation-control.md) used the same primary and dated input versions. Its separate replay, validation and scoring costs are included above. The [joint audit](../docs/batch.md) includes reconstructing all three training-only interventions and testing both separate and shared questions. Per-target timers in [batch.csv](batch.csv) include the structural comparison, the degree calculation and any one-step search. The outer verification also checks the union of the fixed sets. After stricter SDK input parsing, a [second complete run](batch-repeat.json) reproduced the first pass’s logical digest. The extra orders are the remaining four permutations. The [direct parity check](parity.json) runs on two generated examples. The [factored check](restrictions.json) reconstructs all eleven restrictions from training data and sums their parity counts round by round.

## Earlier histories and repair

| Task | Log | Solve | Fresh | Suffix | Query | List | Paired | Ask |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CLINC150 | 87.52 | 0.68 | 55.06 | 59.43 | 36.74 | 20.66 | 0.28 | 3.71 |
| BANKING77 | 94.75 | 0.71 | 59.32 | 64.25 | 44.21 | 24.68 | 0.27 | 3.60 |
| SGD | 47.38 | 0.67 | 35.08 | 25.96 | 6.44 | 5.89 | 0.32 | 4.22 |
| Print orders | 39.38 | 0.93 | 30.63 | 26.45 | 7.96 | 8.14 | 0.68 | 6.44 |

Mean CPU milliseconds. Log includes indexing and scoring both fit and validation requests. Solve includes reachability and discovery of unresolved disagreements. Each repair column covers one uniform withdrawal from the same starting history. A preparatory copy is excluded from these isolated timers. Paired computes dependencies for the whole policy after repair. Ask is the terminal heuristic with a cap of four additional validation labels per history, stopping early when resolved. The full phase includes independent controls and verification.

## Serving the projection

| Task | Compile | Migrate | Rewritten | Reused | Removed | p50 | p95 | p99 | Wall p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CLINC150 | 1.48 | 0.78 | 2.43 | 51.57 | 6.00 | 247.00 | 635.00 | 824.01 | 73,231.51 |
| BANKING77 | 1.43 | 0.59 | 3.09 | 50.91 | 6.00 | 219.00 | 561.00 | 780.03 | 29,986.55 |
| SGD | 8.37 | 1.20 | 3.29 | 320.61 | 36.45 | 35.00 | 59.00 | 104.00 | 61.04 |
| Print orders | 6.16 | 1.64 | 48.56 | 469.44 | 58.00 | 31.00 | 48.00 | 79.01 | 47.84 |

Compile and Migrate are mean CPU milliseconds for fresh versus selective materialization of the serving index after uniform withdrawal. Rewritten, Reused and Removed count mean records. The final four columns are CPU and wall microseconds per deterministic query, measured after later inputs arrive. They exclude model decoding, storage transport and HTTP. Scoped orders and dialogue requests have much smaller eligible pools than unscoped intent queries.

## Storage

| Task | Input | Lists | Query map | List map | Learning | Serving |
|---|---:|---:|---:|---:|---:|---:|
| CLINC150 | 34.84 | 19.28 | 94.51 | 353.62 | 868.98 | 208.13 |
| BANKING77 | 40.62 | 20.03 | 100.35 | 370.16 | 995.67 | 289.71 |
| SGD | 94.90 | 19.42 | 110.41 | 378.05 | 4,009.86 | 610.30 |
| Print orders | 89.97 | 25.84 | 156.69 | 525.72 | 2,954.71 | 650.67 |

Mean KiB per history. Input and Lists are logical serialized bytes before withdrawal. Query map and List map are alternative reverse-link estimates in Python. Learning sums object sizes with shared references counted once across source and lesson records, index, observations, votes, reverse links and feedback dependencies. Serving estimates the compact index after withdrawal and before later ingestion. These are overlapping views of storage. Do not add the columns. The [input definitions](../docs/study.md) describe source transformations.

The distributed numerical files in this directory total 5,557,249 bytes, including both row-level receipts and derived summaries. The external model alone is 522,640,096 bytes. The shared account workbook is 45,622,278 bytes. The pinned intent files and dialogue train and test shards occupy 556,329,059 bytes in the reference checkout. Those input sizes exclude repository history, unused files and inference-engine sources. The model, workbook and corpora are not in this release.

## SQLite operations

| Trial | Rows | KiB in | KiB out | Ingest 4 | Correct | Withdraw | Rollback | Rebuild | Reopen | Read p95 | Wall p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Standalone | 32 | 64 | 64 | 8.181 | 1.305 | 0.976 | 0.518 | 2.220 | 1.828 | 0.089 | 0.102 |
| Standalone | 128 | 188 | 188 | 6.928 | 1.257 | 0.986 | 0.632 | 3.434 | 6.539 | 0.037 | 0.038 |
| Standalone | 512 | 676 | 676 | 9.678 | 2.894 | 1.882 | 1.595 | 13.786 | 25.453 | 0.037 | 0.039 |
| Concurrent | 32 | 64 | 64 | 13.135 | 2.190 | 1.073 | 1.185 | 1.754 | 3.586 | 0.128 | 0.251 |
| Concurrent | 128 | 188 | 188 | 11.570 | 3.046 | 1.885 | 0.785 | 4.200 | 10.223 | 0.147 | 0.177 |
| Concurrent | 512 | 676 | 676 | 14.605 | 4.655 | 2.699 | 2.865 | 25.262 | 39.844 | 0.188 | 0.320 |

Each row uses a new workspace. In and out are allocated SQLite KiB before and after the edits. Operation times are CPU milliseconds. Ingest 4 adds a conversation, image, receipt and document. Each row includes 256 reads and one sample each of correction, withdrawal, rollback, rebuild and reopening. The last column is elapsed milliseconds at the 95th percentile of reads. Concurrent denotes the earlier trial while other study jobs were active. These small trials do not estimate throughput under production load.

## Dated order days

| Event | Calls | Mean CPU ms | Mean elapsed ms | Total CPU s |
|---|---:|---:|---:|---:|
| fresh | 2,365 | 38.137 | 1887.972 | 90.19 |
| full_controls | 2,365 | 23.067 | 1146.452 | 54.55 |
| repair | 2,365 | 12.656 | 582.650 | 29.93 |
| start | 785 | 56.320 | 2697.990 | 44.21 |
| controls | 61,233 | 1.524 | 82.399 | 93.35 |
| load | 2,189 | 1.711 | 74.081 | 3.74 |
| migrate | 2,189 | 1.430 | 41.454 | 3.13 |
| original | 719 | 20.203 | 829.502 | 14.53 |
| rebuild | 2,189 | 1.959 | 54.534 | 4.29 |
| serve | 61,233 | 0.516 | 27.759 | 31.61 |

The chronological study recorded 785 distinct account histories before checking returns. A start creates the account ledger and solves the prior history. Repair and fresh each recompute one removal. Migrate and rebuild measure projection compilation. Serve measures a single issued decision. The outer jobs include reading and filtering the workbook. The [chronological receipt](retail.json) also gives summed logical bytes, object estimates, job and coordinator times.

Consult [resources.csv](resources.csv) for the full measurement grid, including intervention-specific controls, matched CPU differences, wall times, denominators and tail behavior. [phases.json](phases.json) and the [reproduction guide](../docs/run.md) describe the environment.
