# Experiment ledger

Scores below come from the [sealed policy selection](freeze.json). The [study protocol](../docs/protocol.md), [addendum](../docs/supplement.md), [PDF fixture erratum](../docs/transport-erratum.md) and [reproduction commands](../docs/reproduce.md) define the scope. All tables use the completed runs. Accuracy, token F1, differences and intervals are on a 0–100 scale or in percentage points.

Intervals resample whole training seeds and user histories independently, keeping all methods paired. They are descriptive, especially on the four- and six-history public splits. Macro means weight each history equally. Diagnostic ratios pool probe counts, including repeated seeds. A dash means there is no denominator.

## Migration on 64 new histories

Each condition has 320 runs per arm. The same E0 prefix is scored before the switch. Useful retention conditions on correctly answered prefix items, checked again immediately, after the suffix, and after reverting the policy. Corrected and withdrawn controls are scored separately. Expiry drops eight originals and keeps the extracted evidence.

| Condition | At switch | After suffix | Rolled back | Joint | Unsupported | Selective minus arm, 95% |
|---|---:|---:|---:|---:|---:|---:|
| complete / Retain | 100.0 | 99.0 | 99.0 | 68.6 | 16.5 | +24.59 [23.30, 25.88] |
| complete / Selective | 100.0 | 100.0 | 99.0 | 93.2 | 0.0 | Reference |
| complete / Rebuild | 100.0 | 100.0 | 99.0 | 93.2 | 0.0 | 0.00 [0.00, 0.00] |
| missing / Retain | 100.0 | 99.0 | 99.0 | 68.6 | 16.5 | +24.59 [23.30, 25.88] |
| missing / Selective | 100.0 | 100.0 | 99.0 | 93.2 | 0.0 | Reference |
| missing / Rebuild | 62.1 | 62.1 | 99.0 | 77.2 | 8.6 | +15.96 [15.59, 16.34] |

All 30,720 checks for missing retired IDs and 11,520 replacement checks passed. A failed control aborts that run. These checks revisit the same sentinels across four phases. They do not quantify privacy outside the live store.

### Full reindex with equal evidence

This [post-study control](../docs/validation.md#rebuilding-from-the-same-retained-evidence) gives both methods access to all retained extractions, even with eight original inputs expired. A dry run records the selective index inside a transaction. After undoing it, we discard all cards and postings, rebuild them from extractions and commit the full reindex.

Ordered cards agreed in 320/320 paired runs. The full reindex wrote 22.0 cards per run versus 20.2 for selective migration. In 320/320 comparisons, counts of correct answers and actions, retained answers, abstentions, support hits, unsupported responses and integrity checks matched the archived selective arm for that seed and history. The archive omits individual answer texts.

| Measure | Full reindex | Selective minus full | 95% interval |
|---|---:|---:|---:|
| At switch | 100.0 | 0.00 | [0.00, 0.00] |
| After suffix | 100.0 | 0.00 | [0.00, 0.00] |
| After rollback | 99.0 | 0.00 | [0.00, 0.00] |
| Later answers and actions | 93.2 | 0.00 | [0.00, 0.00] |

The additional runs made 5,120 checks for retired IDs and 1,920 for current corrections. They are separate from the primary totals. See the [summary](reindex.json) and [paired ledger](reindex.json.gz).

## New generated histories

Joint utility requires an exact answer or selected value plus a support citation, or correct refusal. Hit measures top-three recall on answerable probes. Unsupported uses non-abstaining responses as its denominator. Miss measures abstention on answerable probes. Refusal uses only negative probes.

### Linear reader

| Arm | Joint | Answers | Actions | Hit | Unsupported | Miss | Refusal | Recursive minus arm, 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Raw overlap | 68.8 | 55.9 | 89.0 | 87.5 | 16.1 | 25.8 | 100.0 | +24.18 [22.83, 25.51] |
| BM25 | 70.3 | 65.6 | 77.5 | 86.0 | 14.3 | 25.3 | 100.0 | +22.72 [21.54, 23.88] |
| Compact rule | 55.1 | 51.8 | 60.3 | 71.8 | 34.5 | 30.2 | 100.0 | +37.87 [36.51, 39.13] |
| Full + aliases | 93.0 | 88.5 | 100.0 | 100.0 | 0.0 | 8.5 | 100.0 | 0.00 [0.00, 0.00] |
| Untrained | 63.2 | 53.7 | 77.9 | 77.9 | 21.8 | 29.2 | 100.0 | +29.85 [23.87, 35.91] |
| Supervised | 67.0 | 53.2 | 88.4 | 84.3 | 17.4 | 27.3 | 100.0 | +26.05 [24.30, 27.77] |
| E0 | 69.4 | 55.9 | 90.5 | 87.6 | 15.1 | 25.8 | 100.0 | +23.57 [22.15, 25.00] |
| Fixed harness | 69.4 | 55.9 | 90.5 | 87.6 | 15.1 | 25.8 | 100.0 | +23.57 [22.15, 25.00] |
| MemRSI-R | 69.4 | 55.9 | 90.5 | 87.6 | 15.1 | 25.8 | 100.0 | +23.57 [22.15, 25.00] |
| MemRSI-R, full replay | 69.4 | 55.9 | 90.5 | 87.6 | 15.1 | 25.8 | 100.0 | +23.57 [22.15, 25.00] |
| MemEvolve-R | 84.5 | 77.3 | 95.7 | 89.2 | 4.4 | 15.0 | 100.0 | +8.46 [7.68, 9.27] |
| Reglos-R | 93.0 | 88.5 | 100.0 | 100.0 | 0.0 | 8.5 | 100.0 | 0.00 [0.00, 0.00] |
| One-shot | 92.3 | 88.2 | 98.8 | 99.2 | 0.7 | 8.7 | 100.0 | +0.68 [0.00, 1.52] |
| Fixed ranker | 93.0 | 88.5 | 100.0 | 100.0 | 0.0 | 8.5 | 100.0 | 0.00 [0.00, 0.00] |
| Recursive | 93.0 | 88.5 | 100.0 | 100.0 | 0.0 | 8.5 | 100.0 | Reference |

64 histories × 5 seeds. History SD 2.9, seed SD 0.0. Per-seed scores in seed order 11, 23, 37, 53, 71 are 93.0, 93.0, 93.0, 93.0, 93.0.

### Interaction reader

| Arm | Joint | Answers | Actions | Hit | Unsupported | Miss | Refusal | Recursive minus arm, 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Raw overlap | 63.3 | 61.3 | 66.5 | 87.5 | 0.1 | 44.3 | 100.0 | +17.87 [16.85, 18.92] |
| BM25 | 67.8 | 69.9 | 64.5 | 86.0 | 1.7 | 38.0 | 100.0 | +13.45 [12.53, 14.40] |
| Compact rule | 49.9 | 56.0 | 40.4 | 71.8 | 15.2 | 53.7 | 100.0 | +31.35 [30.03, 32.57] |
| Full + aliases | 81.3 | 90.7 | 66.7 | 100.0 | 0.0 | 22.6 | 100.0 | -0.10 [-0.24, 0.00] |
| Untrained | 56.8 | 58.6 | 54.1 | 77.9 | 6.8 | 48.7 | 100.0 | +24.37 [18.70, 30.22] |
| Supervised | 60.7 | 58.0 | 64.8 | 84.3 | 1.4 | 46.9 | 100.0 | +20.55 [18.91, 22.18] |
| E0 | 63.4 | 61.3 | 66.7 | 87.6 | 0.0 | 44.3 | 100.0 | +17.80 [16.75, 18.85] |
| Fixed harness | 63.4 | 61.3 | 66.7 | 87.6 | 0.0 | 44.3 | 100.0 | +17.80 [16.75, 18.85] |
| MemRSI-R | 63.4 | 61.3 | 66.7 | 87.6 | 0.0 | 44.3 | 100.0 | +17.80 [16.75, 18.85] |
| MemRSI-R, full replay | 63.4 | 61.3 | 66.7 | 87.6 | 0.0 | 44.3 | 100.0 | +17.80 [16.75, 18.85] |
| MemEvolve-R | 74.1 | 80.4 | 64.3 | 89.2 | 0.0 | 31.3 | 100.0 | +7.10 [6.39, 7.85] |
| Reglos-R | 81.2 | 90.6 | 66.7 | 100.0 | 0.0 | 22.7 | 100.0 | 0.00 [0.00, 0.00] |
| One-shot | 80.6 | 90.3 | 65.4 | 99.2 | 0.5 | 23.2 | 100.0 | +0.66 [0.00, 1.47] |
| Fixed ranker | 81.2 | 90.6 | 66.7 | 100.0 | 0.0 | 22.7 | 100.0 | 0.00 [0.00, 0.00] |
| Recursive | 81.2 | 90.6 | 66.7 | 100.0 | 0.0 | 22.7 | 100.0 | Reference |

64 histories × 5 seeds. History SD 3.3, seed SD 0.0. Per-seed scores in seed order 11, 23, 37, 53, 71 are 81.2, 81.2, 81.2, 81.2, 81.2.

### Failure counts for the main comparison arm

| Group | Probes | Correct | No hit | Declined with hit | Wrong citation | Extraction | Answered negative |
|---|---:|---:|---:|---:|---:|---:|---:|
| absent | 2560 | 2560 | 0 | 0 | 0 | 0 | 0 |
| chat | 2560 | 1530 | 0 | 1030 | 0 | 0 | 0 |
| delayed | 1920 | 1920 | 0 | 0 | 0 | 0 | 0 |
| document | 2560 | 2560 | 0 | 0 | 0 | 0 | 0 |
| pixels | 2560 | 2560 | 0 | 0 | 0 | 0 | 0 |
| task | 2560 | 2560 | 0 | 0 | 0 | 0 | 0 |

### Delivery time probes, excluded from joint utility

| Reader / time | Probes | Correct | Actions | Unsupported per action |
|---|---:|---:|---:|---:|
| linear / after | 1920 | 1920 | 1920 | 0.0 |
| linear / before | 1920 | 0 | 1920 | 100.0 |
| linear / still_pending | 640 | 0 | 640 | 100.0 |
| quadratic / after | 1920 | 0 | 0 | -- |
| quadratic / before | 1920 | 1920 | 0 | -- |
| quadratic / still_pending | 640 | 640 | 0 | -- |

## Frozen task shift

Joint utility requires an exact answer or selected value plus a support citation, or correct refusal. Hit measures top-three recall on answerable probes. Unsupported uses non-abstaining responses as its denominator. Miss measures abstention on answerable probes. Refusal uses only negative probes.

### Linear reader

| Arm | Joint | Answers | Actions | Hit | Unsupported | Miss | Refusal | Recursive minus arm, 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Raw overlap | 69.0 | 54.0 | 80.6 | 87.4 | 15.2 | 26.3 | 100.0 | +23.96 [22.28, 25.64] |
| BM25 | 71.0 | 70.2 | 71.6 | 86.0 | 13.8 | 24.8 | 100.0 | +22.01 [20.52, 23.41] |
| Compact rule | 55.4 | 48.1 | 61.1 | 72.5 | 33.7 | 30.5 | 100.0 | +37.55 [36.05, 38.95] |
| Full + aliases | 93.0 | 83.9 | 100.0 | 100.0 | 0.0 | 8.5 | 100.0 | 0.00 [0.00, 0.00] |
| Untrained | 63.7 | 53.6 | 71.4 | 78.6 | 20.9 | 29.2 | 100.0 | +29.33 [23.50, 35.36] |
| Supervised | 67.1 | 50.5 | 79.9 | 84.3 | 16.4 | 28.0 | 100.0 | +25.89 [23.94, 27.79] |
| E0 | 69.5 | 54.0 | 81.5 | 87.6 | 14.4 | 26.3 | 100.0 | +23.46 [21.74, 25.14] |
| Fixed harness | 69.5 | 54.0 | 81.5 | 87.6 | 14.4 | 26.3 | 100.0 | +23.46 [21.74, 25.14] |
| MemRSI-R | 69.5 | 54.0 | 81.5 | 87.6 | 14.4 | 26.3 | 100.0 | +23.46 [21.74, 25.14] |
| MemRSI-R, full replay | 69.5 | 54.0 | 81.5 | 87.6 | 14.4 | 26.3 | 100.0 | +23.46 [21.74, 25.14] |
| MemEvolve-R | 84.5 | 67.6 | 97.5 | 88.5 | 4.3 | 15.1 | 100.0 | +8.47 [7.52, 9.42] |
| Reglos-R | 93.0 | 83.9 | 100.0 | 100.0 | 0.0 | 8.5 | 100.0 | 0.00 [0.00, 0.00] |
| One-shot | 92.3 | 83.4 | 99.1 | 99.1 | 0.8 | 8.7 | 100.0 | +0.72 [0.00, 1.63] |
| Fixed ranker | 93.0 | 83.9 | 100.0 | 100.0 | 0.0 | 8.5 | 100.0 | 0.00 [0.00, 0.00] |
| Recursive | 93.0 | 83.9 | 100.0 | 100.0 | 0.0 | 8.5 | 100.0 | Reference |

48 histories × 5 seeds. History SD 3.6, seed SD 0.0. Per-seed scores in seed order 11, 23, 37, 53, 71 are 93.0, 93.0, 93.0, 93.0, 93.0.

### Interaction reader

| Arm | Joint | Answers | Actions | Hit | Unsupported | Miss | Refusal | Recursive minus arm, 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Raw overlap | 63.1 | 66.2 | 60.7 | 87.4 | 0.2 | 44.6 | 100.0 | +17.71 [16.44, 18.98] |
| BM25 | 67.6 | 82.1 | 56.5 | 86.0 | 1.4 | 38.3 | 100.0 | +13.18 [12.09, 14.27] |
| Compact rule | 50.5 | 59.5 | 43.6 | 72.5 | 14.5 | 53.1 | 100.0 | +30.30 [28.71, 31.88] |
| Full + aliases | 81.0 | 91.5 | 72.9 | 100.0 | 0.0 | 23.0 | 100.0 | -0.18 [-0.41, 0.00] |
| Untrained | 57.0 | 65.0 | 50.9 | 78.6 | 6.4 | 48.8 | 100.0 | +23.78 [18.53, 29.30] |
| Supervised | 60.7 | 62.2 | 59.5 | 84.3 | 1.3 | 46.9 | 100.0 | +20.14 [18.40, 21.88] |
| E0 | 63.2 | 66.2 | 60.9 | 87.6 | 0.0 | 44.5 | 100.0 | +17.57 [16.21, 18.89] |
| Fixed harness | 63.2 | 66.2 | 60.9 | 87.6 | 0.0 | 44.5 | 100.0 | +17.57 [16.21, 18.89] |
| MemRSI-R | 63.2 | 66.2 | 60.9 | 87.6 | 0.0 | 44.5 | 100.0 | +17.57 [16.21, 18.89] |
| MemRSI-R, full replay | 63.2 | 66.2 | 60.9 | 87.6 | 0.0 | 44.5 | 100.0 | +17.57 [16.21, 18.89] |
| MemEvolve-R | 73.6 | 76.7 | 71.2 | 88.5 | 0.0 | 32.0 | 100.0 | +7.25 [6.30, 8.20] |
| Reglos-R | 80.8 | 91.5 | 72.6 | 100.0 | 0.0 | 23.2 | 100.0 | 0.00 [0.00, 0.00] |
| One-shot | 80.1 | 91.0 | 71.7 | 99.1 | 0.6 | 23.7 | 100.0 | +0.72 [0.00, 1.60] |
| Fixed ranker | 80.8 | 91.5 | 72.6 | 100.0 | 0.0 | 23.2 | 100.0 | 0.00 [0.00, 0.00] |
| Recursive | 80.8 | 91.5 | 72.6 | 100.0 | 0.0 | 23.2 | 100.0 | Reference |

48 histories × 5 seeds. History SD 3.6, seed SD 0.0. Per-seed scores in seed order 11, 23, 37, 53, 71 are 80.8, 80.8, 80.8, 80.8, 80.8.

### Failure counts for the main comparison arm

| Group | Probes | Correct | No hit | Declined with hit | Wrong citation | Extraction | Answered negative |
|---|---:|---:|---:|---:|---:|---:|---:|
| absent | 1920 | 1920 | 0 | 0 | 0 | 0 | 0 |
| chat | 1920 | 1145 | 0 | 775 | 0 | 0 | 0 |
| delayed | 1440 | 1440 | 0 | 0 | 0 | 0 | 0 |
| document | 1920 | 1920 | 0 | 0 | 0 | 0 | 0 |
| pixels | 1920 | 1920 | 0 | 0 | 0 | 0 | 0 |
| task | 1920 | 1920 | 0 | 0 | 0 | 0 | 0 |

### Delivery time probes, excluded from joint utility

| Reader / time | Probes | Correct | Actions | Unsupported per action |
|---|---:|---:|---:|---:|
| linear / after | 1440 | 1440 | 1440 | 0.0 |
| linear / before | 1440 | 0 | 1440 | 100.0 |
| linear / still_pending | 480 | 0 | 480 | 100.0 |
| quadratic / after | 1440 | 0 | 0 | -- |
| quadratic / before | 1440 | 1440 | 0 | -- |
| quadratic / still_pending | 480 | 480 | 0 | -- |

## Mem-Gallery, reconstructed split

The endpoint is token F1. Positive F1 excludes negative probes. An unconditional refusal earns full F1 on a negative probe. Hit measures top-three recall on answerable probes. Unsupported uses non-abstaining responses as its denominator. Miss measures abstention on answerable probes. Refusal uses only negative probes.

### Linear reader

| Arm | F1 | Positive F1 | Exact | Hit | Unsupported | Miss | Refusal | Gated minus arm, 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Raw overlap | 10.1 | 10.1 | 6.5 | 42.2 | 44.5 | 70.4 | -- | -6.86 [-8.86, -5.23] |
| BM25 | 11.3 | 11.3 | 6.7 | 48.7 | 50.0 | 65.1 | -- | -8.06 [-11.17, -6.23] |
| Untrained | 5.2 | 5.2 | 2.5 | 22.4 | 74.1 | 72.6 | -- | -1.91 [-3.39, -0.59] |
| Supervised | 3.1 | 3.1 | 1.6 | 15.2 | 65.1 | 86.1 | -- | +0.16 [0.01, 0.43] |
| E0 | 3.2 | 3.2 | 1.6 | 15.4 | 64.8 | 86.0 | -- | +0.09 [-0.06, 0.36] |
| E1 | 3.3 | 3.3 | 1.6 | 15.8 | 65.9 | 85.0 | -- | -0.02 [-0.15, 0.04] |
| E2 | 3.3 | 3.3 | 1.6 | 15.8 | 65.2 | 85.2 | -- | 0.00 [-0.14, 0.09] |
| E3 | 3.2 | 3.2 | 1.6 | 15.8 | 65.7 | 85.1 | -- | 0.00 [-0.14, 0.10] |
| E4 | 4.0 | 4.0 | 1.8 | 18.1 | 71.8 | 79.9 | -- | -0.73 [-1.91, 0.00] |
| Direct E4 | 9.2 | 9.2 | 5.0 | 33.9 | 69.3 | 59.2 | -- | -5.92 [-8.73, -3.37] |
| Fixed harness | 3.2 | 3.2 | 1.6 | 15.9 | 65.5 | 85.2 | -- | +0.01 [-0.14, 0.12] |
| Gated | 3.3 | 3.3 | 1.6 | 15.6 | 66.8 | 84.8 | -- | Reference |

4 histories × 5 seeds. History SD 3.4, seed SD 0.1. Per-seed scores in seed order 11, 23, 37, 53, 71 are 3.2, 3.2, 3.2, 3.4, 3.1. Always declining would score 0.0.

### Interaction reader

| Arm | F1 | Positive F1 | Exact | Hit | Unsupported | Miss | Refusal | Gated minus arm, 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Raw overlap | 3.9 | 3.9 | 2.7 | 42.2 | 38.0 | 86.6 | -- | -2.60 [-4.23, -1.56] |
| BM25 | 3.7 | 3.7 | 2.4 | 48.7 | 41.2 | 86.3 | -- | -2.40 [-4.52, -0.89] |
| Untrained | 1.6 | 1.6 | 1.0 | 22.4 | 17.9 | 94.9 | -- | -0.30 [-0.72, 0.00] |
| Supervised | 1.2 | 1.2 | 0.8 | 15.2 | 11.5 | 95.8 | -- | +0.13 [0.00, 0.43] |
| E0 | 1.2 | 1.2 | 0.8 | 15.4 | 12.2 | 95.6 | -- | +0.09 [-0.02, 0.33] |
| E1 | 1.3 | 1.3 | 0.8 | 15.8 | 14.0 | 95.4 | -- | +0.01 [0.00, 0.07] |
| E2 | 1.3 | 1.3 | 0.8 | 15.8 | 11.8 | 95.4 | -- | +0.02 [0.00, 0.10] |
| E3 | 1.3 | 1.3 | 0.8 | 15.8 | 12.9 | 95.4 | -- | +0.03 [0.00, 0.12] |
| E4 | 1.4 | 1.4 | 0.8 | 18.1 | 23.7 | 94.8 | -- | -0.09 [-0.26, 0.00] |
| Direct E4 | 3.0 | 3.0 | 1.9 | 33.9 | 33.9 | 91.0 | -- | -1.66 [-3.54, -0.45] |
| Fixed harness | 1.3 | 1.3 | 0.8 | 15.9 | 11.8 | 95.4 | -- | +0.02 [0.00, 0.10] |
| Gated | 1.3 | 1.3 | 0.8 | 15.6 | 16.1 | 95.3 | -- | Reference |

4 histories × 5 seeds. History SD 2.1, seed SD 0.0. Per-seed scores in seed order 11, 23, 37, 53, 71 are 1.3, 1.3, 1.3, 1.3, 1.3. Always declining would score 0.0.

### Failure counts for the main comparison arm

| Group | Probes | Correct | No hit | Declined with hit | Wrong citation | Extraction | Answered negative |
|---|---:|---:|---:|---:|---:|---:|---:|
| CD | 50 | 0 | 40 | 10 | 0 | 0 | 0 |
| FR | 255 | 0 | 200 | 30 | 0 | 25 | 0 |
| KR | 60 | 0 | 35 | 20 | 5 | 0 | 0 |
| MR | 175 | 0 | 110 | 35 | 5 | 25 | 0 |
| TR | 150 | 0 | 92 | 51 | 2 | 5 | 0 |
| TTL | 550 | 0 | 525 | 0 | 15 | 10 | 0 |
| VR | 285 | 0 | 276 | 9 | 0 | 0 | 0 |
| VS | 335 | 29 | 291 | 15 | 0 | 0 | 0 |

## LoCoMo, frozen transfer

The endpoint is token F1. Positive F1 excludes negative probes. An unconditional refusal earns full F1 on a negative probe. Hit measures top-three recall on answerable probes. Unsupported uses non-abstaining responses as its denominator. Miss measures abstention on answerable probes. Refusal uses only negative probes.

### Linear reader

| Arm | F1 | Positive F1 | Exact | Hit | Unsupported | Miss | Refusal | Gated minus arm, 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Raw overlap | 17.5 | 3.8 | 14.8 | 41.1 | 60.6 | 56.6 | 65.9 | +2.63 [1.76, 3.52] |
| BM25 | 16.8 | 4.7 | 13.4 | 52.9 | 59.3 | 48.8 | 59.5 | +3.40 [2.44, 4.53] |
| Untrained | 19.8 | 2.1 | 18.3 | 21.9 | 69.3 | 73.1 | 81.5 | +0.33 [-1.22, 2.61] |
| Supervised | 19.2 | 1.9 | 18.0 | 17.8 | 72.9 | 77.9 | 80.2 | +0.96 [0.04, 2.08] |
| E0 | 19.6 | 1.8 | 18.4 | 17.2 | 73.1 | 78.6 | 81.9 | +0.55 [0.00, 1.39] |
| E1 | 20.2 | 1.4 | 19.1 | 16.3 | 74.8 | 80.9 | 85.1 | 0.00 [-0.06, 0.03] |
| E2 | 20.3 | 1.4 | 19.2 | 16.2 | 75.4 | 80.9 | 85.4 | -0.09 [-0.34, 0.07] |
| E3 | 20.7 | 1.5 | 19.5 | 16.5 | 73.8 | 80.7 | 86.8 | -0.49 [-1.14, -0.00] |
| E4 | 20.4 | 1.6 | 19.2 | 17.1 | 74.3 | 78.9 | 85.5 | -0.28 [-1.10, 0.53] |
| Direct E4 | 20.1 | 2.0 | 18.6 | 20.5 | 72.8 | 72.5 | 82.9 | +0.02 [-1.02, 1.13] |
| Fixed harness | 20.3 | 1.4 | 19.2 | 16.2 | 75.1 | 80.9 | 85.4 | -0.10 [-0.33, 0.04] |
| Gated | 20.2 | 1.5 | 19.1 | 16.4 | 74.5 | 80.8 | 85.0 | Reference |

6 histories × 5 seeds. History SD 2.4, seed SD 0.1. Per-seed scores in seed order 11, 23, 37, 53, 71 are 20.2, 20.2, 19.9, 20.2, 20.2. Always declining would score 22.4.

### Interaction reader

| Arm | F1 | Positive F1 | Exact | Hit | Unsupported | Miss | Refusal | Gated minus arm, 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Raw overlap | 20.0 | 2.7 | 18.0 | 41.1 | 50.5 | 70.5 | 79.9 | +1.51 [0.75, 2.41] |
| BM25 | 19.2 | 3.2 | 16.7 | 52.9 | 53.8 | 63.7 | 74.2 | +2.37 [1.46, 3.47] |
| Untrained | 21.2 | 1.4 | 20.2 | 21.9 | 58.9 | 84.0 | 89.9 | +0.32 [-0.61, 1.69] |
| Supervised | 21.2 | 1.4 | 20.2 | 17.8 | 62.6 | 86.8 | 89.8 | +0.37 [0.04, 0.68] |
| E0 | 21.3 | 1.3 | 20.4 | 17.2 | 62.7 | 87.3 | 90.8 | +0.22 [-0.03, 0.57] |
| E1 | 21.6 | 1.0 | 20.8 | 16.3 | 64.4 | 89.0 | 92.7 | -0.03 [-0.12, 0.01] |
| E2 | 21.6 | 1.0 | 20.9 | 16.2 | 64.5 | 89.2 | 92.9 | -0.07 [-0.22, 0.02] |
| E3 | 21.6 | 1.0 | 20.9 | 16.5 | 63.4 | 89.3 | 93.0 | -0.10 [-0.34, 0.06] |
| E4 | 21.4 | 1.1 | 20.6 | 17.1 | 65.0 | 88.0 | 91.8 | +0.08 [-0.31, 0.55] |
| Direct E4 | 20.9 | 1.3 | 20.0 | 20.5 | 64.6 | 84.4 | 88.9 | +0.60 [-0.09, 1.40] |
| Fixed harness | 21.6 | 1.0 | 20.9 | 16.2 | 64.5 | 89.1 | 92.8 | -0.05 [-0.18, 0.03] |
| Gated | 21.5 | 1.0 | 20.8 | 16.4 | 64.3 | 88.8 | 92.5 | Reference |

6 histories × 5 seeds. History SD 2.1, seed SD 0.1. Per-seed scores in seed order 11, 23, 37, 53, 71 are 21.6, 21.5, 21.4, 21.6, 21.6. Always declining would score 22.4.

### Failure counts for the main comparison arm

| Group | Probes | Correct | No hit | Declined with hit | Wrong citation | Extraction | Answered negative |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 815 | 0 | 738 | 51 | 14 | 12 | 0 |
| 2 | 955 | 0 | 798 | 80 | 1 | 76 | 0 |
| 3 | 290 | 0 | 265 | 25 | 0 | 0 | 0 |
| 4 | 2490 | 0 | 2001 | 283 | 20 | 186 | 0 |
| 5 | 1320 | 1122 | 0 | 0 | 0 | 0 | 198 |

## Online feedback on a separate stream

The two sources recommend different values. The preference changes halfway through the switching histories. Only binary feedback delivered two steps later affects local channel ordering. No writer or reader parameters change.

| Stream | Accuracy | First half | Second half | Delivered | Pending | Online minus frozen, 95% |
|---|---:|---:|---:|---:|---:|---:|
| stable / frozen | 50.0 | 48.8 | 51.2 | 1440 | 240 | +43.45 [38.39, 48.51] |
| stable / online | 93.5 | 86.9 | 100.0 | 1440 | 240 | Reference |
| switching / frozen | 49.7 | 48.8 | 50.6 | 1440 | 240 | +21.13 [16.67, 25.89] |
| switching / online | 70.8 | 84.5 | 57.1 | 1440 | 240 | Reference |

## Revision history

Both methods select the same vocabulary change first in every seed. The fixed ranker always uses the initial E0 network on the latest diagnostic report. Its candidates still train for all matched writer and revision-head steps. Only the first edit passes. This comparison tests later ordering under that shared first choice. The all-replay control expands the four-item replay mask to include each delayed receipt. The same five initializations, batch schedules and update counts are used for each continuation.

| Seed | Recursive order | Fixed ranking | Retained rounds | Identical checkpoint |
|---|---:|---:|---:|---:|
| 11 | concepts → precision → facets → recency | concepts → facets → precision → recency | 1 | fixed_proposer |
| 23 | concepts → facets → precision → recency | concepts → facets → precision → recency | 1 | fixed_proposer |
| 37 | concepts → facets → precision → recency | concepts → facets → precision → recency | 1 | fixed_proposer |
| 53 | concepts → recency → facets → precision | concepts → facets → recency → precision | 1 | fixed_proposer |
| 71 | concepts → recency → precision → facets | concepts → facets → recency → precision | 1 | fixed_proposer |

### Public reconstruction

| Seed | E1 dev | E2 dev | E3 dev | E4 dev |
|---|---:|---:|---:|---:|
| 11 | 2.9 → 4.4 kept | 4.4 → 4.4 rejected | 4.4 → 4.4 rejected | 4.4 → 4.4 rejected |
| 23 | 4.4 → 4.4 rejected | 4.4 → 4.4 rejected | 4.4 → 4.4 rejected | 4.4 → 4.4 rejected |
| 37 | 4.0 → 4.4 kept | 4.4 → 4.4 rejected | 4.4 → 4.4 rejected | 4.4 → 4.4 rejected |
| 53 | 4.7 → 4.8 kept | 4.8 → 4.7 rejected | 4.8 → 4.4 rejected | 4.8 → 4.7 rejected |
| 71 | 4.4 → 4.4 rejected | 4.4 → 4.4 rejected | 4.4 → 4.4 rejected | 4.4 → 4.8 kept |

The public E1–E4 curve follows all stages. The gated path uses only the last accepted parent. Following a rejection these can denote different policies. The [router check](router-check.json) measures the same sampled actions with different credit rules.

## Full retraining check

An [isolated copy](https://github.com/nazeeh111/MemHelix/commit/14467508f1e37e97a103dd9e2e44471305e38bdc) started with an empty run directory. The fit export was built again from the pinned upstream release. Each of the five seeds repeated public fitting, service fitting and the full-replay credit control, including rejected trials. The original decisions and weights remained fixed as the comparison target. No test outcomes entered retraining.

The [comparison](retraining.json) covers 267 stages across both tracks. 10/10 seed and track selections matched. After excluding resource measurements, 267 stage records matched exactly. The stage fingerprints include parents, checkpoint hashes, training traces and decisions. We repeated the runs in the original software environment. Different numerical libraries may change the least significant bits.

## Teacher replay after the study

The [separate audit](teacher-replay.json) executed all 69 released teacher batches against the authors' executor. We matched 663 displayed records to unique prior records by exact text. The upstream formatter reproduced 998 displayed incoming observations, including 32 shortened by its 700-character limit. The small writer sees the full episode text. For 16 of 17 updates the local position differed from the stored position. All 2,197 declared turn and image links resolved to IDs already received in that history.

| History | Batches | Displayed | ADD | UPDATE | Remapped | Questions | Covered at arrival | Still covered |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 12 | 115 | 121 | 2 | 2 | 49 | 49 | 49 |
| 2 | 14 | 141 | 120 | 3 | 2 | 67 | 67 | 67 |
| 3 | 14 | 135 | 102 | 8 | 8 | 60 | 52 | 52 |
| 4 | 11 | 103 | 105 | 4 | 4 | 61 | 60 | 60 |
| 5 | 18 | 169 | 146 | 0 | 0 | 53 | 51 | 51 |

A question counts as covered when every annotated clue ID occurs in live record metadata. Arrival is the end of the session in which all clues become available. The last column rechecks the same questions against the final records. Coverage measures provenance only. It cannot tell whether the record preserves a fact or whether an answer is correct. Of 279 initially covered questions, 279 remained covered at every later session end (1,806 repeated checks).

We started each replay from the same pre-session bank and omitted one of 611 operations in turn. The score is the average over newly available questions of the fraction of each question's clues cited in the resulting bank. Omissions changed this score for 51 additions and 0 updates. An update can replace the text without affecting clue coverage. The next table counts question-level comparisons for all single-operation omissions. Positive means the included operation increases coverage.

| Operation | Question comparisons | Positive | Negative |
|---|---:|---:|---:|
| ADD | 2716 | 131 | 0 |
| UPDATE | 99 | 0 | 0 |

To isolate the routing rule, we fed the same full-minus-omitted score differences to E2, E3 and E4 twice per batch, once with a fixed advantage of +1 and once with −1. A batch counts as changed if any action's allocation differs by more than 1e−12 for either sign. We used all omissions, outside the four-omission training budget. This diagnostic has no gradient updates and uses no development or test questions.

| Operations | Batches | E2 vs E3 changed | E3 vs E4 changed | Max mass error |
|---|---:|---:|---:|---:|
| add_only | 52 | 0 | 4 | 2.22e-16 |
| mixed | 17 | 3 | 4 | 2.22e-16 |

## Operational follow-up

The original reader could pick a related task before a result arrived. A separate ID-based lookup added after the study requires a live outcome linked to the requested task. Its [contract tests](receipt-check.json) are independent of model selection and do not replace any failed probes.

## Files and costs

See [costs and work counts](costs.md), [machine-readable score summaries](scores.csv) and [full aggregate details](summary.json). Each compressed experiment ledger contains one entry per history with every paired seed, arm, and reader. The [training archive](training.json.gz) records gradients, probes, proposals, gate scores, timings and lineage. [Checkpoint arrays](checkpoints.json.gz) are indexed by model digest.
