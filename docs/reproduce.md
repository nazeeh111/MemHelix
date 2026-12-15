# Reproducing the study

Run from a clean checkout with Python 3.12. The service needs only NumPy, Pillow and pypdf. Measured versions were NumPy 2.3.5, Pillow 13.0.0 and pypdf 6.21.4. Minor changes in floating point, rendering libraries or SQLite affect exact hashes, timings and byte counts. Use the archived numerical weights for the exact policies under test.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python -m unittest discover -v
python -m research.freeze verify
python -m research.analyze
```

The last command recomputes the summaries from the shipped per-history records. The independent units are user histories, crossed with five training seeds. None of the commands above needs a GPU, an API key or a corpus download.

## Inputs for a full run

Use the [original licensing terms](provenance.md). The pinned LoCoMo data is for permitted noncommercial evaluation only. Store it outside the distribution.

```sh
mkdir -p .local
git clone https://github.com/Litong-Liu/MemRSI.git .local/upstream
git -C .local/upstream checkout --detach c294fbe0f6236469a53ce9d9f27b3901942e189d
git clone https://github.com/snap-research/locomo.git .local/locomo
git -C .local/locomo checkout --detach 3eb6f2c585f5e1699204e3c3bdf7adc5c28cb376
python -m research.prepare --audit .local/audit.json
```

Preparation validates the teacher batches and creates a separate tree with 109 training and 32 development sessions, the teacher file and the small upstream modules imported by training. The four held-out speaker histories stay out of the fit tree. A reproducibility checkout that already contains published test results cannot recreate blindness. For an independent selection experiment, isolate the fit tree and supply an unseen final set to a separate evaluator.

## Train

The released readers are frozen. To replay their initialization independently, write them to a temporary directory, leaving the frozen files intact.

```sh
python -c 'from pathlib import Path; from research.readers import fit; print(fit(output=Path(".local/readers")))'
python -m research.fit_gallery
python -m research.fit_service
python -m research.credit_control
python -m research.freeze compare
```

The first two training jobs are independent. The final control requires the service E0 checkpoints. The job modules accept `--seeds 11 23` or any subset of 11, 23, 37, 53, 71. Assign disjoint seed lists to concurrent workers. Each stage atomically writes a model and execution record under `runs/qualified`. Repeating a job verifies the contract, parent, and checksums before resuming. A partially written stage restarts at its deterministic block boundary. The scripts never accept arbitrary code from a model.

The comparison hashes every selected and rejected model. If a platform changes the last bits, report the affected stage and compare the plans, scores and gate decisions. The archived checkpoint map in `results/checkpoints.json.gz` is keyed by canonical model SHA-256. Extract one for use in a fresh store with the following command.

```sh
python - <<'PY'
from research.freeze import verify, model_map
from research.prepare import save
record, models = verify()
save(".local/policy.json", model_map(record, models, "service", 23)["recursive"].dump())
PY
memhelix install --db example.sqlite .local/policy.json
```

## Score the published selection

```sh
python -m research.evaluate service shift online
python -m research.evaluate gallery locomo
python -m research.evaluate migration
python -m research.evaluate collect
python -m research.analyze
```

Each part accepts zero-based `--shard I --shards N`. The migration job opens real SQLite files and is the largest operation. For example, run `python -m research.evaluate migration --shard 0 --shards 2` and the corresponding shard 1, then collect. One checkpoint per history goes under `runs/scored/<seal>`. Collection replaces the local numeric score files and timings. Use a disposable checkout. Never combine results from different seals. A matching seal verifies bytes and selected lineage, without independently attesting to the absence of human inspection.

For a new study in a separate copy, keep the original release intact, prepare the inputs, train all arms, and supply the predeclared deployment seed's E0 and selected manager as the packaged models. `python -m research.freeze create` requires a fresh destination with no freeze.json. It samples a new test namespace after confirming every selection. Commit the frozen bundle before evaluation. It remains possible to evaluate the published selection without retraining.

## Interpretation

Read [the protocol](protocol.md) and [pre-test addendum](supplement.md). The public trajectory always runs E1–E4, including after a rejection. The separately gated path is called `promoted`. The service tracks test useful retention, action selection, missed abstention, false recall and temporal availability. The online stream is a separate, intentionally simple two-channel trust problem. An action is a choice among cited values. No real-world side effect or account access is simulated as a successful external action.

### Check the released artifacts

```sh
python -m research.check_results
python -m research.report
python -m research.paper
python -m research.bundle
```

The result checker verifies the exact experiment cells and counts, all ledger digests, deletion and replacement checks, macro means and replay coverage. The paper build requires pdfLaTeX and Poppler. It writes the submission ZIP, extracts that ZIP into a clean directory, compiles the extracted source three times without shell escape and renders the PDF pages. See [paper instructions](../paper/README.md).

After preparing the fit-only data, `python -m research.replay_selection` independently repeats the chosen seed's supervised initialization, initial RL and one selected continuation without reading evaluation examples or selecting a new edit. The saved [replay record](../results/replay.json) reports the three hash comparisons and its separate cost. The promotion archive also supports `python -m research.decisions --seed 23 --trial 2` to view a specific proposal. `python -m research.check_credit` compares the three anchored routers on the exact same sampled transactions.

The runtime receipt interface and its [post-study contract checks](../results/receipt-check.json) are outside the original scoring path. Reproduce that operational check independently with `python -m research.receipt_check`. The unmodified failed pre-receipt decisions remain in the frozen study.
