# What was fixed before scoring

The [primary protocol](../docs/study.md) and [separately registered budget analysis](../docs/questionnaires.md) specify the four tasks, interventions, controls and scope of the guarantees. The numerical archives in this directory contain fitted policies and measured diagnostics. Raw source text and pretrained language-model weights are excluded.

| Record | How to read it |
|---|---|
| [Registration](freeze.json) | Hashes of the primary contract, implementation, corpora, frozen prior and language reader |
| [Supplement](structure-freeze.json) | Additional structural bound, linked to the primary digest |
| [Adaptation](adapt.json.gz) | 147 histories crossed with five seeds, all three withdrawals, full-feedback policy paths, compatible sets, label acquisitions, ablations and timing |
| [Budget analysis](structure.json.gz) | Seed 11 for the same histories and interventions, with bounds for every disputed pending request |
| [Training receipt](training.json) | Checksums, logical result digests and pre-evaluation consistency checks |
| [Constructed family](tree.json) | Width, cost bounds and complete path tests for six tree depths |
| [Initialization](initialization.json) | Supervised fit time, rows and parameter count. The [released prior](../memhelix/evolution/prior.json) includes all counts and weights |

```sh
python -m study.check --training
python -m study.replay studio --history 3 --seed 11
```

A complete run uses `python -m study.run adapt` followed by `python -m study.structure run`. The two readers and the separate language-model process require a verified frozen parent. See the [reproduction guide](../docs/run.md).
