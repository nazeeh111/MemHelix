"""Write readable Markdown tables from sealed measurements without pasting private traces."""

from __future__ import annotations

import json

from .freeze import RESULTS, TRAINING, unpack
from .paper import LABELS, PUBLIC, SERVICE, delta, interval, pct


def tab(headers, rows):
    return "\n".join(
        [
            "| " + " | ".join(headers) + " |",
            "|---|" + "---:|" * (len(headers) - 1),
            *["| " + " | ".join(str(v) for v in r) + " |" for r in rows],
        ]
    )


def report(data):
    s = data["parts"]
    lines = [
        "# Experiment ledger",
        "Scores below come from the [sealed policy selection](freeze.json). The [study protocol](../docs/protocol.md), [addendum](../docs/supplement.md), [PDF fixture erratum](../docs/transport-erratum.md) and [reproduction commands](../docs/reproduce.md) define the scope. All tables use the completed runs. Accuracy, token F1, differences and intervals are on a 0–100 scale or in percentage points.",
        "Intervals resample whole training seeds and user histories independently, keeping all methods paired. They are descriptive, especially on the four- and six-history public splits. Macro means weight each history equally. Diagnostic ratios pool probe counts, including repeated seeds. A dash means there is no denominator.",
        "## Migration on 64 new histories",
        "Each condition has 320 runs per arm. The same E0 prefix is scored before the switch. Useful retention conditions on correctly answered prefix items, checked again immediately, after the suffix, and after reverting the policy. Corrected and withdrawn controls are scored separately. Expiry drops eight originals and keeps the extracted evidence.",
    ]

    def arm(p, c, k):
        return s[p]["arms"][c + "/" + k]

    def diff(p, c, k, metric=None):
        a = s[p]["contrasts"].get(c + "/" + k)
        if not a:
            return "Reference"
        d = a[metric or s[p]["estimator"]]
        return f"{delta(d['mean'])} {interval(d)}"

    rows = []
    for c in ("complete", "missing"):
        for k in ("old", "selective", "rebuild"):
            a = arm("migration", c, k)
            rows.append(
                [
                    c + " / " + LABELS[k],
                    pct(a["retention"]["mean"]),
                    pct(a["later_retention"]["mean"]),
                    pct(a["rollback_retention"]["mean"]),
                    pct(a["score"]["mean"]),
                    pct(a["pooled"]["unsupported_rate"]),
                    diff("migration", c, k),
                ]
            )
    lines.append(
        tab(
            [
                "Condition",
                "At switch",
                "After suffix",
                "Rolled back",
                "Joint",
                "Unsupported",
                "Selective minus arm, 95%",
            ],
            rows,
        )
    )
    ma = s["migration"]["arms"].values()
    n = sum(a["integrity"]["absent_ids"] for a in ma)
    v = sum(a["integrity"]["verified_corrections"] for a in ma)
    lines.append(
        f"All {n:,} checks for missing retired IDs and {v:,} replacement checks passed. A failed control aborts that run. These checks revisit the same sentinels across four phases. They do not quantify privacy outside the live store."
    )
    for p, title in (
        ("service", "New generated histories"),
        ("shift", "Frozen task shift"),
        ("gallery", "Mem-Gallery, reconstructed split"),
        ("locomo", "LoCoMo, frozen transfer"),
    ):
        public = p in ("gallery", "locomo")
        write = s[p]["target"]
        lines.append("## " + title)
        lines.append(
            (
                "The endpoint is token F1. Positive F1 excludes negative probes. An unconditional refusal earns full F1 on a negative probe. "
                if public
                else "Joint utility requires an exact answer or selected value plus a support citation, or correct refusal. "
            )
            + "Hit measures top-three recall on answerable probes. Unsupported uses non-abstaining responses as its denominator. Miss measures abstention on answerable probes. Refusal uses only negative probes."
        )
        for reader, caption in (("linear", "Linear reader"), ("quadratic", "Interaction reader")):
            lines.append("### " + caption)
            rows = []
            for k in PUBLIC if public else SERVICE:
                a = arm(p, reader, k)
                t = a["pooled"]
                if public:
                    columns = [pct(a["positive_f1"]["mean"]), pct(t["exact_rate"])]
                else:
                    columns = [pct(a["macro"]["answer_accuracy"]), pct(a["macro"]["success"])]
                rows.append(
                    [
                        LABELS.get(k, k),
                        pct(a["score"]["mean"]),
                        *columns,
                        pct(t["hit3"]),
                        pct(t["unsupported_rate"]),
                        pct(t["false_abstention"]),
                        pct(t["refusal"]),
                        diff(p, reader, k),
                    ]
                )
            lines.append(
                tab(
                    [
                        "Arm",
                        *(
                            ["F1", "Positive F1", "Exact"]
                            if public
                            else ["Joint", "Answers", "Actions"]
                        ),
                        "Hit",
                        "Unsupported",
                        "Miss",
                        "Refusal",
                        LABELS[write] + " minus arm, 95%",
                    ],
                    rows,
                )
            )
            a = arm(p, reader, write)
            carry = a["score"]
            details = (
                f"{carry['histories']} histories × {carry['seeds']} seeds. "
                f"History SD {pct(carry['history_sd'])}, seed SD {pct(carry['seed_sd'])}. "
                f"Per-seed scores in seed order 11, 23, 37, 53, 71 are "
                + ", ".join(pct(z) for z in a["per_seed"])
                + "."
            )
            if public:
                details += f" Always declining would score {pct(a['always_decline']['mean'])}."
            lines.append(details)
        a = arm(p, "linear", write)
        lines.append("### Failure counts for the main comparison arm")
        rows = []
        for group, d in sorted(a["by_group"].items()):
            rows.append(
                [
                    group,
                    d["n"],
                    d["correct"],
                    *(
                        d.get("error_" + key, 0)
                        for key in (
                            "retrieval",
                            "abstained",
                            "wrong_source",
                            "extraction",
                            "false_recall",
                        )
                    ),
                ]
            )
        lines.append(
            tab(
                [
                    "Group",
                    "Probes",
                    "Correct",
                    "No hit",
                    "Declined with hit",
                    "Wrong citation",
                    "Extraction",
                    "Answered negative",
                ],
                rows,
            )
        )
        if not public:
            rows = []
            for reader in ("linear", "quadratic"):
                for phase, item in arm(p, reader, write)["delivery"].items():
                    rows.append(
                        [
                            reader + " / " + phase,
                            item["n"],
                            item["correct"],
                            item["responded"],
                            pct(item["unsupported_rate"]),
                        ]
                    )
            lines.append("### Delivery time probes, excluded from joint utility")
            lines.append(
                tab(
                    ["Reader / time", "Probes", "Correct", "Actions", "Unsupported per action"],
                    rows,
                )
            )
    lines += [
        "## Online feedback on a separate stream",
        "The two sources recommend different values. The preference changes halfway through the switching histories. Only binary feedback delivered two steps later affects local channel ordering. No writer or reader parameters change.",
    ]
    rows = []
    for c in ("stable", "switching"):
        for k in ("frozen", "online"):
            a = arm("online", c, k)
            t = a["pooled"]
            rows.append(
                [
                    c + " / " + k,
                    pct(a["score"]["mean"]),
                    pct(2 * t["first"] / t["n"]),
                    pct(2 * t["second"] / t["n"]),
                    t["available_signals"],
                    t["pending"],
                    diff("online", c, k),
                ]
            )
    lines.append(
        tab(
            [
                "Stream",
                "Accuracy",
                "First half",
                "Second half",
                "Delivered",
                "Pending",
                "Online minus frozen, 95%",
            ],
            rows,
        )
    )
    lines += [
        "## Revision history",
        "Both methods select the same vocabulary change first in every seed. The fixed ranker always uses the initial E0 network on the latest diagnostic report. Its candidates still train for all matched writer and revision-head steps. Only the first edit passes. This comparison tests later ordering under that shared first choice. The all-replay control expands the four-item replay mask to include each delayed receipt. The same five initializations, batch schedules and update counts are used for each continuation.",
    ]
    logs = unpack(TRAINING)
    rows = []
    for seed, v in data["training"]["service"]["deployments"].items():
        rows.append(
            [
                seed,
                " → ".join(v["order"]["recursive"]),
                " → ".join(v["order"]["fixed_proposer"]),
                ", ".join(map(str, v["retained"])),
                ", ".join(v["same_as"]),
            ]
        )
    lines.append(
        tab(
            ["Seed", "Recursive order", "Fixed ranking", "Retained rounds", "Identical checkpoint"],
            rows,
        )
    )
    lines.append("### Public reconstruction")
    rows = []
    for seed, r in logs["gallery"].items():
        seq = r["log"]
        scores = []
        for stage in range(1, 5):
            info = seq[f"trial_E{stage}"]["info"]
            scores.append(
                f"{pct(info['prior']['token_f1'])} → {pct(info['dev']['token_f1'])} "
                + ("kept" if info["accepted"] else "rejected")
            )
        rows.append([seed, *scores])
    lines.append(tab(["Seed", "E1 dev", "E2 dev", "E3 dev", "E4 dev"], rows))
    lines.append(
        "The public E1–E4 curve follows all stages. The gated path uses only the last accepted parent. Following a rejection these can denote different policies. The [router check](router-check.json) measures the same sampled actions with different credit rules."
    )
    lines.append("## Operational follow-up")
    lines.append(
        "The original reader could pick a related task before a result arrived. A separate ID-based lookup added after the study requires a live outcome linked to the requested task. Its [contract tests](receipt-check.json) are independent of model selection and do not replace any failed probes."
    )
    lines += [
        "## Files and costs",
        "See [costs and work counts](costs.md), [machine-readable score summaries](scores.csv) and [full aggregate details](summary.json). Each compressed experiment ledger contains one entry per history with every paired seed, arm, and reader. The [training archive](training.json.gz) records gradients, probes, proposals, gate scores, timings and lineage. [Checkpoint arrays](checkpoints.json.gz) are indexed by model digest.",
    ]
    return "\n\n".join(lines) + "\n"


def costs(data):
    sections = [
        "# Measured costs",
        "Training and scoring ran locally on a shared ARM64 host. CPU time counts process execution. Worker minutes sum elapsed durations and overlap across workers. Peak RSS is a process high-water mark. Worker contention makes these clocks unsuitable for capacity planning. The service calls below use actual on-disk SQLite stores. No paid API calls or billed accelerator jobs were used. Electricity and machine purchase costs were not metered.",
    ]
    for name, track in data["training"].items():
        sections.append(
            "## " + ("Public reconstruction" if name == "gallery" else "Generated service task")
        )
        c = track["process"]
        sections.append(
            f"Total preparation and fitting across the workers used {c['cpu_s']:.2f} CPU s and {c['wall_s'] / 60:.2f} summed worker min. Peak process RSS was {c['peak_rss_bytes'] / 2**20:.1f} MiB."
        )
        rows = []
        for stage, d in track["by_stage"].items():
            rows.append(
                [
                    stage,
                    d["trials"],
                    d["updates"],
                    d["head_updates"],
                    d["zero_gradient_steps"],
                    f"{d['cpu_s']:.3f}",
                    f"{d['wall_s']:.2f}",
                ]
            )
        sections.append(
            tab(
                ["Block", "Runs", "Updates", "Head steps", "Zero gradients", "CPU s", "Wall s"],
                rows,
            )
        )
        sections.append(
            tab(
                ["Work count", "Total"],
                [[k, f"{v:,}"] for k, v in sorted(track["counts"].items())],
            )
        )
        if track["coverage"]:
            sections.append(
                tab(
                    ["Measured counterfactual writes", "Number"],
                    list(sorted(track["coverage"].items())),
                )
            )
    sections += [
        "Group and question counts include rejected trials. The training ledger includes actual work shared between the public unconditional and gated paths only once. Diagnostic counterfactual history counts include the baseline. Guard checks count calls, each covering several database operations. Fitting the two frozen readers is separate, with timings in [the reader receipt](readers.json).",
        "## Evaluation compute",
        "Bank construction is timed per requested seed and policy. Identical plans, recipes and rules reuse outputs within one history. A unique ranking feeds both readers. Cache reuse reduces offline work. Do not infer per-arm latency from these clocks. Setup times include verification and input loading. History clocks include input generation where applicable. Writing result archives and analysis are outside the measurement.",
    ]
    rows = []
    for part, d in data["parts"].items():
        c = d["cost"]
        rows.append(
            [
                part,
                c["executions"],
                c.get("cache_hits", 0),
                f"{c['setup']['cpu_s']:.2f}",
                f"{c['cpu_s']:.2f}",
                f"{(c['setup']['wall_s'] + c['wall_s']) / 60:.2f}",
                f"{c['peak_rss_bytes'] / 2**20:.1f}",
            ]
        )
    sections.append(
        tab(
            [
                "Part",
                "Executions",
                "Cache hits",
                "Setup CPU s",
                "History CPU s",
                "Worker min",
                "Peak MiB",
            ],
            rows,
        )
    )
    sections += [
        "For retrieval tasks an execution is one reader on a unique projected history. For online and migration tests it is one complete arm-history-seed run. The summary also records shared ranking counts and read times.",
        "## Migration and serving",
        "All times below are milliseconds. Ingestion and suffix clocks include fixture extraction, inserts and validity operations. The switch column includes transaction and projection overhead. Read latency covers retrieval, extractive answering and the returned citation, excluding network transport. Each arm uses its own database.",
    ]
    rows, storage = [], []
    for k, d in data["parts"]["migration"]["arms"].items():
        ms = d["ms"]
        old = k.endswith("/old")
        rows.append(
            [
                k,
                f"{ms['ingest']['median']:.2f}",
                f"{ms['suffix']['median']:.2f}",
                "--" if old else f"{ms['wall']['median']:.2f}",
                "--" if old else f"{ms['wall']['p95']:.2f}",
                "--" if old else f"{ms['cpu']['median']:.2f}",
                f"{ms['rollback']['median']:.2f}",
                f"{ms['serve']['median']:.2f}",
                f"{ms['serve']['p95']:.2f}",
            ]
        )
        for stage in ("before", "after", "final"):
            a = d[stage]
            storage.append(
                [
                    k + " / " + stage,
                    *(
                        f"{a[j]['mean']:.0f}"
                        for j in (
                            "raw_bytes",
                            "evidence_bytes",
                            "posting_payload_bytes",
                            "model_bytes",
                            "database_bytes",
                        )
                    ),
                ]
            )
    sections.append(
        tab(["Arm", "Ingest", "Suffix", "Switch", "p95", "CPU", "Rollback", "Read", "p95"], rows)
    )
    sections.append(
        "Medians unless marked p95. The retain arm did not switch. The rollback control recompiled the old policy in all arms."
    )
    sections.append(
        tab(["Arm and stage", "Raw B", "Extracted B", "Postings B", "Model B", "File B"], storage)
    )
    sections.append(
        "Mean bytes. Postings count the logical term and source-ID payload. The SQLite file includes all tables, retirement entries, indexes, unused pages and revision records. File size and logical payloads are different accounting bases. The in-memory study also includes key and text byte proxies, word counts and served excerpt sizes in the full summary. Preliminary interrupted runs, packaging, setup of external software and authoring the paper are excluded."
    )
    return "\n\n".join(sections) + "\n"


if __name__ == "__main__":
    data = json.loads((RESULTS / "summary.json").read_text())
    (RESULTS / "README.md").write_text(report(data))
    (RESULTS / "costs.md").write_text(costs(data))
