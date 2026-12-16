# Repeat the decision study

Start from the repository root in a Python 3.11+ environment with Git. The primary protocol was [committed before the 735 fits](https://github.com/nazeeh111/MemHelix/commit/dcbbe23d7c1a604304ef299bd2f0a114735f75c5). The [separate structural analysis](https://github.com/nazeeh111/MemHelix/commit/693d62cdc4cf02630a8c527429750e1b57451c12) was defined during adaptation, before later queries were evaluated. The primary numerical contract is immutable. It does not include the supplemental algorithm or any report generator.

## Quick check

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python -m unittest tests.evolution.test_service.Deployment.test_deleted_absent_after_migration_restart_and_rollback -v
python -m unittest tests.evolution.test_gates tests.evolution.test_coupling tests.test_strategy -v
python -m unittest tests.evolution.test_study tests.test_analysis -v
```

These checks require no downloaded corpora or language model. They cover an on-disk withdrawal through two connections and reopening, fresh reconstruction, exhaustively enumerated labels, coupled witnesses, minimax cost and structural bounds. The generated fixture passes through adaptation, scoring and a substitute for the language reader's transport. That substitute only tests the interface.

## Rebuild the inputs

```sh
python -m study.fetch
python -m study.prior runs/public
```

The fetcher downloads three pinned public repositories into `runs/public`. It rejects a mismatched populated checkout. See [input definitions](study.md) and [attribution](../NOTICE). The prior command fits the supervised model again and compares the serialized counts and all weights with the packaged checkpoint. No outside data are required for the generated print orders. The reference environment uses CPython 3.12.16, NumPy 2.3.5, Pillow 13.0.0 and pypdf 6.21.4 on Apple silicon.

## Adaptation and repair

```sh
export PYTHONHASHSEED=0
export VECLIB_MAXIMUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1
python -m study.run adapt --jobs 4
python -m study.structure run
python -m study.check --folder runs/controlled --training --write
```

The adaptation phase reads only training partitions. Each history and seed has an atomic checkpoint under `runs/controlled/checkpoints/adapt`. Rerun the same command after interruption. Mismatched contract hashes and wrong indices cause an error. A complete archive is checked and reused. Choose another `--out` to repeat from scratch. Scoring requires a complete pre-evaluation archive stamped with the registered digest. The structural study independently recomputes seed 11 and checks how many judgments can affect each pending request. It never opens a reserved test partition.

The controller archive contains the starting program, the full-feedback path after each round, final states of competing controllers, parameters of the ridge comparator, compatible policy sets after each audit choice, counts and runtime measurements. It contains no benchmark text, images or pretrained reader weights. Each eight-digit policy string gives program indices for the eight routing states in order. See [the program definitions](../memhelix/evolution/index.py), [promotion code](../memhelix/evolution/gates.py) and [acquisition code](../memhelix/evolution/audit.py).

## Score the frozen archive

```sh
python -m study.run score --jobs 2
```

This stage consumes the fitted archive. It opens the reserved test cases, constructs eligible evidence lists and measures two frozen response rules. No score flows back to training. The primary data are public and the generated splits are reproducible. This is a procedural holdout, not a private challenge server. Do not use any published score as new tuning data and still describe the same cases as unseen.

## Optional language-model reader

The transfer phase needs one public model blob and a separate local executable. Neither is bundled. The reference reader is the 522,640,096-byte [Qwen3-0.6B Q4_K_M artifact](https://ollama.com/library/qwen3%3A0.6b-q4_K_M/blobs/7f4030143c1c). Fetching a tag alone cannot verify its contents. The implementation hashes the entire file and rejects a mismatch.

```text
7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa
```

On an Apple silicon Mac with Clang and Accelerate, use the pinned CPU build. Object files are checkpointed in `runs/reader`. An existing compiler or engine mismatch requires a fresh build directory. Set `MODEL` to the verified GGUF file on the machine running the study.

```sh
python -m study.fetch --engine
python -m study.build_reader --list
python -m study.build_reader --jobs 2
python -m study.run reader --jobs 2 --binary runs/reader/choice --model "$MODEL"
```

The engine is [llama.cpp at revision 1579b025](https://github.com/ggml-org/llama.cpp/tree/1579b02545274244eb159d204218d8dfab37baf0). The study uses one CPU thread per decoder, no GPU layers, the published chat template with thinking disabled and constrained next-token selection among letters. The [prompt builder](../study/choice.py) presents the first source for each distinct candidate, plus a decline option. The [decoder](../study/choice.cpp) clears context between requests. One process can serve a sequence of requests. For other platforms, link the same C++ source against this engine's C API. Floating-point differences across builds can change decisions. A digest match is stronger evidence of replication than a similar average.

## Verify, analyze and replay

```sh
python -m study.check
python -m study.report --check
python -m study.check --folder runs/controlled --write
python -m study.replay studio --history 3 --seed 11 --score
python -m study.replay clinc --history 0 --seed 37 --score
python -m study.replay bank --history 10 --seed 23 --score
python -m study.replay sgd --history 15 --seed 53 --score
python -m study.tree
python -m study.profile
```

The first verification checks the released archives in `evidence`. The report check regenerates all seven CSV summaries in a temporary directory and compares their hashes and the phase costs. The third command writes verification receipts for newly computed archives in the run directory. Compare the logical digests, which ignore host-dependent resource measurements. Compressed file hashes cover the measured copy. The four single-history commands correspond to a post-study re-execution, one history per primary task, that matched the recorded policies and later action counts. Each replay rebuilds every withdrawal, control and audit choice and can compare the later outcomes. Use `--receipts runs/controlled` to target a fresh replication. The studio replay needs only the repository. The other tasks use the pinned inputs.

The tree command reruns the deterministic separation in the paper. The profile command measures three generated on-disk workspaces and stores host-specific resource data separately. For the paper's bootstrap, arms stay paired and each label group or user history is sampled as a unit. The uncertainty code is in [analysis.py](../study/analysis.py). All job timings are descriptive.

## Reading an archive

```python
from study.seal import unpack

trial = unpack("evidence/adapt.json.gz")["records"][0]
result = trial["scenarios"]["random"]
print(trial["task"], trial["seed"], result["policy"])
print(result["possible"])
print(result["trajectory"]["terminal"])
```

The top-level compressed JSON contains a SHA-256 of the canonical data and a `data` object. The stable result digest includes the per-history decisions, with runtime, memory and model latency omitted. The pre-evaluation archive has no parent. The two scoring archives name its logical digest. This makes it possible to check whether the same frozen policies were evaluated.

## Additional analyses and manuscripts

The [chronological follow-up](retail.md) has its own registration, workbook and verification. The [canonical comparison](canonical.md) only needs the original training data and generated examples. It does not use the reserved scoring partitions.

```sh
python -m study.retail_report
python -m study.matched
python -m study.diagnostics
python -m study.gate_report
python -m study.cost_report
python -m study.compiler synthetic --check
python -m study.compiler training --check
python -m tests.check_compiler
python -m study.tables
python -m study.explorer
python -m study.distribution
node --test tests/inspector.test.mjs tests/explorer.test.mjs
```

The report checks read published aggregates or numerical receipts except for the generated compiler examples, which they construct afresh. The distribution verifier checks membership, file hashes, the wheel metadata and the archived submission sources. For typesetting, use the [main article build](../paper/README.md) or the [pilot build](../pilot/README.md). Each build compiles the files extracted from its own ZIP and renders each PDF page for visual review.

## Compare outcomes on identical requests

Two secondary analyses were added after scoring. Neither one changes the study policies, study partitions, promotion gate or downstream weights. `python -m study.diagnostics` recomputes paired changes in correct values, correct declines and overall accuracy from the frozen per-history scores. The two contributions have the same denominator and add to the overall change. Conditional rates use their own nonempty or empty targets.

`python -m study.matched` joins the deterministic reader's decision scores with the archived constrained reader on exactly four requests per history at seed 11. The archived rows hold correctness bits in prior, full and partial order. They exclude the enriched stratum. With the pinned corpora from the earlier steps, reproduce the deterministic side from the original controllers and compare the resulting paired table.

```sh
python -m study.matched --run --data runs/public --out runs/matched
cmp runs/matched/reader-pairs.csv evidence/reader-pairs.csv
```

This command verifies all 40 deterministic scores in aggregate per controller and history before retaining the first four results. It checkpoints each history in the output directory. A repeated run reuses matching checkpoints. Use a new output directory for a fresh timing run. The command needs neither the external language model nor its inference binary. For a separate check of the archived language responses see below.

## Resolve pending requests together

The [queue study](batch.md) uses only earlier evidence and pending requests. Its [additional bound](spectrum.md) and one-step planner were designed after the structural results were known. The following commands recompute both counts and intervals from the released numeric receipts and run a truth-table check.

```sh
python -m study.batch
python -m study.batch_report
python -m study.parity
python -m study.order_report
python -m study.cubes
python -m unittest tests.test_spectrum tests.test_restrictions -v
```

With the pinned training corpora available, recompute all 147 histories at seed 11. Use an empty folder for an independent timing run or reuse the existing checkpoints to resume.

```sh
python -m study.batch --run --data runs/public --out runs/batch
python -m study.batch_report --folder runs/batch --write
cmp runs/batch/queue.csv evidence/queue.csv
```

The logical digest of `batch.json.gz` excludes machine-dependent timings. `batch.csv` also reports measured CPU and elapsed nanoseconds. Its timing columns will differ between runs. In `queue.csv`, the denominator includes every history, even when all pending requests were already determined.

The direct parity check generates two histories locally. It exhausts a pair of binary restrictions and compares signed outcome counts with the [witness file](../evidence/parity.json). The [additional order sensitivity check](queue-robustness.md) replays the remaining four permutations. Its interval report combines them with the seed-11 results above.

```sh
python -m study.batch_seeds --run --data runs/public --out runs/batch-orders --jobs 2
python -m study.order_report --first runs/batch --folder runs/batch-orders --write
cmp runs/batch-orders/queue-orders.csv evidence/queue-orders.csv
```

The step-by-step [parity verification](spectrum.md) applies to every interval left open by the original structural bound across the five orders. `python -m study.cubes` checks the supplied margins and projected outputs without downloading any inputs. Reconstruct those numerical certificates from training records with the following commands.

```sh
python -m study.cubes --run --data runs/public --out runs/restrictions
python -c 'from pathlib import Path; import json; print(json.loads(Path("evidence/restrictions.json").read_text())["result"])'
```

The two result hashes should agree. The `cost` metadata varies by host. The file contains integer comparisons, ordinal positions, class indices and projected output groups. The raw orders, dialogue and intent text stay outside the repository.

## Compare validation and unconditional deployment

The [secondary analysis](validation-control.md) measures what validation changes while preserving each fitting schedule. The published policies and scores had already been evaluated. The same primary and dated histories are reused. There is no additional holdout. The fit command reads the earlier partitions and reconstructs the validated controllers, then saves its unconditional paths. Only the score command supplies later cases. Use the input repositories above and the workbook from the [dated study](retail.md). Set `BOOK` to the downloaded XLSX path. The shared scoring history has no influence on any learned policy.

```sh
python -m study.gate_control primary fit --source runs/public --jobs 2
python -m study.gate_control dated fit --source "$BOOK" --jobs 2
python -m study.gate_control primary score --source runs/public --jobs 2
python -m study.gate_control dated score --source "$BOOK" --jobs 2
python -m study.gate_report --folder runs/gates --write
cmp runs/gates/gate.csv evidence/gate.csv
```

Each command reuses matching checkpoints in `runs/gates`. A clean measurement uses a fresh output folder specified with `--out` for all four runs and `--folder` for the report. The scoring job requires the complete fit checkpoint for that population. The verifier checks the original policy paths when recorded, proposal edit limits, per-intervention scores for all three original controls and the decision denominators. Running `python -m study.gate_report` alone checks the release without any external corpora.

## Check the inference binary

After the primary study, four frozen histories were selected for a second software check. The reader uses the same model hash, its own process and a rebuild of the pinned native engine. The subset comprises CLINC 0, banking 10, dialogue 15 and orders 3, each at seed 11. It includes any enriched request for those histories separately from the first four questions. This check compares option counts, selected indices, prompt token counts, support metrics and scores to the frozen receipt. It has no effect on promotion. Use a separate output directory for another build.

```sh
python -m study.build_reader --build runs/repeat-engine --jobs 2
python -m study.reader_check --binary runs/repeat-engine/choice --model "$MODEL"
python -m study.reader_check
```

The final command verifies the published subset against the complete reader archive without calling a model. The 522,640,096-byte weights stay on the machine running inference. Decoder binaries can differ by build environment.

## Rebuild the shipped package

The release build used CPython 3.12.16, pip 26.3, setuptools 84.2.1 and wheel 0.48.0 on macOS arm64. Start from a clean Git checkout with the SDK dependencies installed. The builder copies only tracked package inputs to a temporary directory, disables network dependency resolution, fixes the ZIP timestamp and checks every RECORD entry. It installs to a fresh target, exercises an on-disk demo from outside the source tree and compares the new bytes to the published wheel.

```sh
python -m pip install pip==26.3 setuptools==84.2.1 wheel==0.48.0
python -m study.build_wheel
```

For a different toolchain use `python -m study.build_wheel --write --folder runs/rebuilt` to test and save a separate copy. Build metadata and DEFLATE output can differ across environments. The [download checksums](../downloads/SHA256SUMS) cover the published bytes.
