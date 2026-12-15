# MemHelix 0.1.0 downloads

The [versioned source archive](https://github.com/nazeeh111/MemHelix/archive/refs/tags/v0.1.0.zip) contains these files, the Python SDK, the training pipeline and the full study. For a package-only installation, download the [Python wheel](memhelix-0.1.0-py3-none-any.whl) and run the following commands in a Python 3.11 or newer environment.

```sh
python3 -m pip install ./memhelix-0.1.0-py3-none-any.whl
memhelix demo --step
```

Open the downloaded [offline walkthrough](walkthrough.html) in a browser to trace five sample answers and the four training decisions. This snapshot contains six generated sources. It works without the Python service or a network. Only the live demo lets you stop before delivery and follow the correction.

| Artifact | Contents |
| --- | --- |
| [Paper](../paper/paper.pdf) and [LaTeX ZIP](../paper/arxiv-source.zip) | Unbranded manuscript and all source files for pdfLaTeX |
| [Weights](../results/checkpoints.json.gz) | 229 numeric model checkpoints by SHA-256 |
| [Training](../results/training.json.gz) | Stages, parents, proposed changes, optimization traces and gate receipts |
| [Scores](../results/scores.csv) | 118 comparison rows with uncertainty across histories and seeds |

From the root of a checkout at tag `v0.1.0`, verify the seven artifacts against [SHA256SUMS](SHA256SUMS) with `shasum -a 256 -c downloads/SHA256SUMS`. See the [reproduction guide](../docs/reproduce.md) for data access and ablations. No benchmark corpus or third-party adapter is included.
