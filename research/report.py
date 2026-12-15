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


def teacher_report():
    audit = json.loads((RESULTS / "teacher-replay.json").read_text())
    t = audit["counts"]
    rows = [
        [
            i + 1,
            h["sessions"],
            h["displayed"],
            h["ADD"],
            h.get("UPDATE", 0),
            h["remapped"],
            h["questions"],
            h["fully_linked_at_arrival"],
            h["still_fully_linked"],
        ]
        for i, h in enumerate(audit["histories"])
    ]
    columns = [
        "History",
        "Batches",
        "Displayed",
        "ADD",
        "UPDATE",
        "Remapped",
        "Questions",
        "Covered at arrival",
        "Still covered",
    ]
    return [
        "## Teacher replay after the study",
        f"The [separate audit](teacher-replay.json) executed all {t['sessions']} released teacher batches "
        f"against the authors' executor. We matched {t['displayed']} displayed records to unique "
        f"prior records by exact text. The upstream formatter reproduced {t['verified_observations']:,} "
        f"displayed incoming observations, including {t['shortened_observations']} shortened by "
        "its 700-character limit. The small writer sees the full episode text. "
        f"For {t['remapped']} of {t['UPDATE']} updates the local "
        f"position differed from the stored position. All {t['declared_links']:,} declared turn and "
        "image links resolved to IDs already received in that history.",
        tab(columns, rows),
        "A question counts as covered when every annotated clue ID occurs in live record metadata. "
        "Arrival is the end of the session in which all clues become available. The last column "
        "rechecks the same questions against the final records. Coverage measures provenance only. "
        "It cannot tell whether the record preserves a fact or whether an answer is correct. "
        f"Of {t['fully_linked_at_arrival']} initially covered questions, "
        f"{t['fully_linked_throughout']} remained covered at every later session end "
        f"({t['later_session_checks']:,} repeated checks).",
        f"We started each replay from the same pre-session bank and omitted one of {t['omissions']} operations in turn. "
        "The score is the average over newly available questions of the fraction of each question's "
        f"clues cited in the resulting bank. Omissions changed this score for {t['nonzero_ADD']} "
        f"additions and {t['nonzero_UPDATE']} updates. An update can replace the text without "
        "affecting clue coverage. The next table counts question-level comparisons for all "
        "single-operation omissions. Positive means the included operation increases coverage.",
        tab(
            ["Operation", "Question comparisons", "Positive", "Negative"],
            [
                [op, t["questions_compared_" + op], t["positive_" + op], t["negative_" + op]]
                for op in ("ADD", "UPDATE")
            ],
        ),
        "To isolate the routing rule, we fed the same full-minus-omitted score differences to "
        "E2, E3 and E4 twice per batch, once with a fixed advantage of +1 and once with −1. "
        "A batch counts as changed if any action's allocation differs by more than 1e−12 "
        "for either sign. We used all omissions, outside the four-omission training budget. "
        "This diagnostic has no gradient updates and uses no development or test questions.",
        tab(
            ["Operations", "Batches", "E2 vs E3 changed", "E3 vs E4 changed", "Max mass error"],
            [
                [
                    name,
                    d["sessions_with_questions"],
                    d["changed_e2_e3"],
                    d["changed_e3_e4"],
                    f"{d['max_mass_error']:.3g}",
                ]
                for name, d in audit["credit_unit_probes"].items()
            ],
        ),
    ]


def reindex_report():
    c = json.loads((RESULTS / "reindex.json").read_text())
    fields = [
        ("retention", "At switch"),
        ("later_retention", "After suffix"),
        ("rollback_retention", "After rollback"),
        ("utility", "Later answers and actions"),
    ]
    rows = []
    for key, name in fields:
        d = c["selective_minus_full"][key]
        rows.append([name, pct(d["full_mean"]), delta(d["mean"]), interval(d)])
    return [
        "### Full reindex with equal evidence",
        "This [post-study control](../docs/validation.md#rebuilding-from-the-same-retained-evidence) "
        "gives both methods access to all retained extractions, even with eight original inputs expired. "
        "A dry run records the selective index inside a transaction. After undoing it, we discard "
        "all cards and postings, rebuild them from extractions and commit the full reindex.",
        f"Ordered cards agreed in {c['same_ordered_cards']}/{c['cases']} paired runs. "
        f"The full reindex wrote {c['rewritten']:.1f} cards per run versus "
        f"{c['selective_writes']:.1f} for selective migration. In {c['same_counts']}/{c['cases']} "
        "comparisons, counts of correct answers and actions, retained answers, abstentions, "
        "support hits, unsupported responses and integrity checks matched the archived selective "
        "arm for that seed and history. The archive omits individual answer texts.",
        tab(["Measure", "Full reindex", "Selective minus full", "95% interval"], rows),
        f"The additional runs made {c['retired_id_checks']:,} checks for retired IDs and "
        f"{c['replacement_checks']:,} for current corrections. They are separate from the "
        "primary totals. See the [summary](reindex.json) and [paired ledger](reindex.json.gz).",
    ]


def repeat_report():
    rpt = json.loads((RESULTS / "retraining.json").read_text())
    equal = sum(r["selection_matched"] for r in rpt["records"])
    return [
        "## Full retraining check",
        "An [isolated copy](https://github.com/nazeeh111/MemHelix/commit/14467508f1e37e97a103dd9e2e44471305e38bdc) "
        "started with an empty run directory. The fit export was built again from the pinned "
        "upstream release. Each of the five seeds repeated public fitting, service fitting and "
        "the full-replay credit control, including rejected trials. The original decisions and "
        "weights remained fixed as the comparison target. No test outcomes entered retraining.",
        f"The [comparison](retraining.json) covers {rpt['stages']} stages across both tracks. "
        f"{equal}/{len(rpt['records'])} seed and track selections matched. "
        f"After excluding resource measurements, {rpt['stages'] - len(rpt['differences'])} stage records matched exactly. "
        "The stage fingerprints include parents, checkpoint hashes, training traces and decisions. "
        "We repeated the runs in the original software environment. Different numerical libraries "
        "may change the least significant bits.",
    ]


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
    lines.extend(reindex_report())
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
            [
                "Seed",
                "Recursive order",
                "Fixed ranking",
                "Retained rounds",
                "Identical checkpoint",
            ],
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
    lines.extend(repeat_report())
    lines.extend(teacher_report())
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
    sections.extend(
        [
            "## Additional checks",
            "Measured separately from the main runs. These figures include the local input preparation within each check.",
            tab(
                ["Check", "CPU s", "Elapsed s", "Peak MiB"],
                [
                    [
                        f"[{label}]({file})",
                        f"{d['cpu_s']:.2f}",
                        f"{d['wall_s']:.2f}",
                        f"{d['peak_rss_bytes'] / 2**20:.1f}",
                    ]
                    for label, file in [
                        ("Sampled credit comparison", "router-check.json"),
                        ("Teacher executor and all omissions", "teacher-replay.json"),
                        ("Selected policy replay", "replay.json"),
                        ("Task lookup", "receipt-check.json"),
                    ]
                    for d in [json.loads((RESULTS / file).read_text())["cost"]]
                ],
            ),
        ]
    )
    repeat = json.loads((RESULTS / "retraining.json").read_text())["worker_totals"]
    equal = json.loads((RESULTS / "reindex.json").read_text())["cost"]
    sections += [
        "## Separate repeat and equal-evidence control",
        "Worker seconds are summed over the workers, including periods of overlap. The "
        "training repeat counts gallery, service and replay-control jobs. The reindex "
        "experiment includes setup and all checks on the disposable stores.",
        tab(
            ["Run", "CPU s", "Worker s", "Peak MiB"],
            [
                [
                    name,
                    f"{c['cpu_s']:.2f}",
                    f"{c['wall_s']:.2f}",
                    f"{c['peak_rss_bytes'] / 2**20:.1f}",
                ]
                for name, c in [("Full retraining", repeat), ("Full reindex", equal)]
            ],
        ),
        tab(
            ["Full reindex", "Median ms", "p95 ms"],
            [
                [label, f"{equal[k]['median_ms']:.2f}", f"{equal[k]['p95_ms']:.2f}"]
                for k, label in (
                    ("full_plan", "Clear, check and rewrite"),
                    ("full_plan_cpu", "Clear, check and rewrite CPU"),
                    ("both_plans_and_commit", "Both projections, comparison and commit"),
                    ("reads", "Later answer"),
                )
            ],
        ),
        f"Mean final file size was {equal['final_file_bytes'] / 1024:.1f} KiB. "
        "The selective dry run may warm the full plan. The switch timings include both paths "
        "and cannot measure a relative speedup. The extra controls are excluded from the "
        "main training and evaluation totals.",
    ]
    return "\n\n".join(sections) + "\n"


if __name__ == "__main__":
    data = json.loads((RESULTS / "summary.json").read_text())
    (RESULTS / "README.md").write_text(report(data))
    (RESULTS / "costs.md").write_text(costs(data))
