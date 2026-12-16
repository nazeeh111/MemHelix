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
python -m research.retraining
```

The first two training jobs are independent. The final control requires the service E0 checkpoints. The job modules accept `--seeds 11 23` or any subset of 11, 23, 37, 53, 71. Assign disjoint seed lists to concurrent workers. Each stage atomically writes a model and execution record under `runs/qualified`. Repeating a job verifies the contract, parent, and checksums before resuming. A partially written stage restarts at its deterministic block boundary. The scripts never accept arbitrary code from a model.

The comparison hashes every selected and rejected model. The retraining check also compares each named stage, including its parent, proposal, acceptance, diagnostic metrics and training trace. It writes `runs/retraining.json`. Timing differences are recorded separately. Use an empty run directory for an independent repeat. Checking the original run directory tests only consistency.

For the [released training repeat](../results/retraining.json) we used an isolated archive of [the corrected pre-scoring tree](https://github.com/nazeeh111/MemHelix/commit/14467508f1e37e97a103dd9e2e44471305e38bdc). Its fit tree was rebuilt from the pinned upstream release. Three workers each handled one seed at a time, running the gallery, service and full-replay credit jobs in that order. We checked the repeated stages from the release checkout with `python -m research.retraining --runs PATH_TO_REPEAT/runs/qualified`. No published score tables are needed inside an isolated training copy.

If a platform changes the last bits, report the affected stage and compare the plans, scores and gate decisions. The archived checkpoint map in `results/checkpoints.json.gz` is keyed by canonical model SHA-256. Extract one for use in a fresh store with the following command.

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
python -m research.reindex
```

Each part accepts zero-based `--shard I --shards N`. The migration job opens real SQLite files and is the largest operation. For example, run `python -m research.evaluate migration --shard 0 --shards 2` and the corresponding shard 1, then collect. One checkpoint per history goes under `runs/scored/<seal>`. Collection replaces the local numeric score files and timings. Use a disposable checkout. Never combine results from different seals. A matching seal verifies bytes and selected lineage, without independently attesting to the absence of human inspection.

The [equal-evidence reindex](validation.md#rebuilding-from-the-same-retained-evidence) is a post-study diagnostic. It uses the existing migration ledger as its reference. The command above scores and collects all 64 histories, with a resumable checkpoint per history under `runs/reindex`. For two workers use `python -m research.reindex --shard 0 --shards 2` and the corresponding shard 1, then `python -m research.reindex --collect`. The additional control binds the original scores and timings by digest. After regenerating the main receipts, also regenerate the control before checking the results. Changing the main manifest or the control code selects a new run directory.

For a new study in a separate copy, keep the original release intact, prepare the inputs, train all arms, and supply the predeclared deployment seed's E0 and selected manager as the packaged models. `python -m research.freeze create` requires a fresh destination with no freeze.json. It samples a new test namespace after confirming every selection. Commit the frozen bundle before evaluation. It remains possible to evaluate the published selection without retraining.

## What to compare

| Question | Entry point and interpretation |
| --- | --- |
| What is reproduced directly? | [Preparation](../research/prepare.py) checks released actions and replays ten recorded frontier decisions. [Teacher replay](../research/teacher_replay.py) executes the five training dialogues with released teacher transactions with the released executor. Neither reruns the generative teacher or the original judge. |
| What follows supervised initialization? | [Learning](../research/learn.py) fits the write policy, shares each block's starting state across its eight samples and computes rewards from separate candidate indexes. E0 takes 20 updates. Every ten-update continuation samples 320 transactions with two optimizer passes. The original ten-step schedule draws 640. |
| What do the public credit controls vary? | [Public fitting](../research/fit_gallery.py) compares fixed session credit, the E1–E4 path, strict promotion and E4 throughout. Direct E4 here starts at supervised initialization and takes 60 updates. The [authors' fixed E4 control](https://github.com/Litong-Liu/MemRSI/blob/c294fbe0f6236469a53ce9d9f27b3901942e189d/docs/EVOLUTION.md) takes 104. The routers come from the pinned release. Their inputs are reconstructed marginal effects on local index actions. |
| Does a changing proposer help? | [Service fitting](../research/fit_service.py) compares four opportunities to propose and train, a fixed E0 ranker, a single proposal followed by 40 updates, fixed-harness training and credit changes. Each uses the same scheduled continuation data. The [full-replay control](../research/credit_control.py) adds all omitted fifth writes. |
| How strong are training-free alternatives? | The same service job tests raw history, BM25 and static aliases. MemEvolve-R mutates a small population. Reglos-R screens an edit for non-regression with the second reader. These use the same four executable edits as the learned search and do not reproduce either original coding agent. |
| What changes at inference? | [Held-out scoring](../research/heldout.py) freezes both readers and policies for unseen histories, shifted tasks, reader transfer and delivery probes. Only the [separate online track](../research/online.py) adapts its source preference from binary correctness two turns after each action. |
| Is the retention comparison sensitive to evidence access? | [Migration](../research/migration.py) compares keeping the old system, selective reindexing and reconstruction from raw originals. [Reindex](../research/reindex.py) repeats the expiry condition with the same retained extractions on both sides. |

## Interpretation

Read [the protocol](protocol.md) and [pre-test addendum](supplement.md). The public trajectory always runs E1–E4, including after a rejection. The separately gated path is called `promoted`. The service tracks test useful retention, action selection, missed abstention, false recall and temporal availability. The online stream is a separate, intentionally simple two-channel trust problem. An action is a choice among cited values. No real-world side effect or account access is simulated as a successful external action.

### Check the released artifacts

```sh
python -m research.check_results
python -m research.report
python -m research.paper
python -m research.bundle --source pilot --render .local/pilot-pages
```

The result checker verifies the exact experiment cells and counts, all ledger digests, deletion and replacement checks, macro means and replay coverage. The paper build requires pdfLaTeX and Poppler. It writes the submission ZIP, extracts that ZIP into a clean directory, compiles the extracted source three times without shell escape and renders the PDF pages. See [paper instructions](../pilot/README.md).

After preparing the fit-only data, `python -m research.replay_selection` independently repeats the chosen seed's supervised initialization, initial RL and one selected continuation without reading evaluation examples or selecting a new edit. The saved [replay record](../results/replay.json) reports the three hash comparisons and its separate cost. The promotion archive also supports `python -m research.decisions --seed 23 --trial 2` to view a specific proposal. `python -m research.check_credit` compares the three anchored routers on the exact same sampled transactions.

After preparation, run `python -m research.teacher_replay` for the [post-study teacher audit](../results/README.md#teacher-replay-after-the-study). This requires only the fit tree and frozen release. It constructs the five teacher histories in order, using the already displayed retrieval lists to resolve update indices. The replay verifies each incoming observation with the upstream formatter, checks display boundaries and maps displayed text only when the match is exact and unique. Every execution gets a deep copy of the same input. A mutated bank or a failed match aborts the run. It uses the authors' executor, checks targets and non-target records, and replays each batch from the identical pre-session state with one operation removed. The unit-advantage comparison uses clue coverage as a diagnostic and has no effect on training or selection. The [output](../results/teacher-replay.json) contains counts, timing and floating-point differences, without source text.

The runtime receipt interface and its [post-study contract checks](../results/receipt-check.json) are outside the original scoring path. Reproduce that operational check independently with `python -m research.receipt_check`. The unmodified failed pre-receipt decisions remain in the frozen study.
