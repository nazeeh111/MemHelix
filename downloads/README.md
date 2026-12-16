# MemHelix 0.2.0

The [complete source release](https://github.com/nazeeh111/MemHelix/archive/refs/tags/v0.2.0.zip) includes the SDK, server, study code, numerical receipts and papers. The [Python wheel](memhelix-0.2.0-py3-none-any.whl) installs the service and its packaged weights with Python 3.11 or newer.

```sh
python3 -m pip install ./memhelix-0.2.0-py3-none-any.whl
memhelix-view demo
```

The live inspector runs on [localhost](http://127.0.0.1:8766/). Keep the unauthenticated service on a trusted machine. The following two files also open independently from disk.

* [Decision walkthrough](decisions.html) shows how the evidence, promotion and answer change over nine steps. Its inputs are generated.
* [Results explorer](evaluation.html) reads only embedded aggregates. Select task, withdrawal, reader, label budget and question strategy to compare task errors, unresolved decisions and computation. The dated-orders view uses equal account weights and no session permutations. Paired checks compare the readers on the same 588 requests, isolate validation effects, show the cost of sharing judgments and let you adjust the credit given for a correct decline.

| Download | What is included |
|---|---|
| [Main paper](../paper/paper.pdf) · [LaTeX](../paper/arxiv-source.zip) | Decision recovery, canonical gates, cost bounds, chronological follow-up and limitations |
| [Supervised weights](../memhelix/evolution/prior.json) · [Policy archive](../evidence/adapt.json.gz) | Starting model, numeric controllers, validation outcomes, fitted controls and audit choices |
| [Queue audits](../docs/spectrum.md) · [Examples](../evidence/parity.json) | Exact integer bounds, binary witnesses and a direct replay requiring only generated records |
| [Measurement index](../evidence/README.md) | Paired reports, verification receipts, reader transfer and resource costs |
| [Pilot paper](../pilot/paper.pdf) · [LaTeX](../pilot/arxiv-source.zip) | Write-policy evolution, selective migration and the earlier public benchmark study |
| [Pilot weights](../results/checkpoints.json.gz) · [Training traces](../results/training.json.gz) | 229 checkpoints and the training stages, including rejected edits |
| [Earlier walkthrough](walkthrough.html) · [Earlier wheel](memhelix-0.1.0-py3-none-any.whl) | Original write-policy inspector and historical release of the SDK |

From the checkout root, verify both sets of files.

```sh
shasum -a 256 -c downloads/SHA256SUMS
shasum -a 256 -c downloads/PILOT-SHA256SUMS
python -m study.distribution
```

The earlier wheel is preserved byte for byte. The current pilot paper adds a disclosure and moves into its own directory. The original [0.1.0 tag](https://github.com/nazeeh111/MemHelix/tree/v0.1.0) and its checksum file remain available. The two SDKs have different database formats. The new wheel contains both. See [NOTICE](../NOTICE) for terms and attribution. No corpus files or third-party language-model weights are redistributed.
