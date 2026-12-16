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
python -m study.tree
python -m study.profile
```

The first verification checks the released archives in `evidence`. The report check regenerates all seven CSV summaries in a temporary directory and compares their hashes and the phase costs. The third command writes verification receipts for newly computed archives in the run directory. Compare the logical digests, which ignore host-dependent resource measurements. Compressed file hashes cover the measured copy. The single-history replay rebuilds every withdrawal, control and audit choice and can compare the later outcomes. Use `--receipts runs/controlled` to target a fresh replication. The studio replay needs only the repository. The other tasks use the pinned inputs.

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
