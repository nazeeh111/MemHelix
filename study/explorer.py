"""Generate one portable, aggregate-only report with no network dependencies."""

import argparse
import json
from pathlib import Path

from .analysis import TASK_NAMES
from .check import ROOT
from .report import load

COLUMNS = (
    "n",
    "correct",
    "definite",
    "declined",
    "ambiguous",
    "useful",
    "emitted",
    "wrong_value",
    "wrong_replay",
    "no_source",
    "kept_base",
    "kept",
    "accuracy_lo",
    "accuracy_hi",
    "coverage_lo",
    "coverage_hi",
    "empty_target",
    "false_recall",
)


def grid(labels, rows):
    head = "".join(f'<th scope="col">{v}</th>' for v in labels)
    body = "".join(
        '<tr><th scope="row">'
        + name
        + "</th>"
        + "".join(f"<td>{v}</td>" for v in values)
        + "</tr>"
        for name, *values in rows
    )
    return f'<div class="scroll" tabindex="0" role="region" aria-label="{labels[0]}"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def comparisons(folder):
    """Within-schedule contrasts and the cost of one fixed set per queue."""
    estimates = {(r["task"], r["schedule"], r["metric"]): r for r in load(folder, "gate")}
    summary = {
        (r["task"], r["target"]): r for r in load(folder, "batch") if r["intervention"] == "random"
    }
    grades = []
    for t, name in {**TASK_NAMES, "dated": "Returning customers"}.items():
        for schedule, title in (("sequential", "Rounds"), ("pooled", "Pooled")):

            def rate(key):
                return float(estimates[t, schedule, key]["rate"]) * 100

            z = estimates[t, schedule, "accuracy_gain"]

            def signed(field):
                x = 100 * float(z[field])
                return (f"{x:+.2f}" if abs(x) >= 0.005 else "0.00").replace("-", "−")

            grades.append(
                (
                    name,
                    title,
                    f"{rate('validated'):.2f}%",
                    f"{rate('unconditional'):.2f}%",
                    f"{signed('rate')} <small>[{signed('rate_lo')}, {signed('rate_hi')}]</small>",
                    f"{rate('policy_changed'):.1f}%",
                    f"{rate('action_changed'):.2f}%",
                )
            )
    validation = grid(
        [
            "Task",
            "Update",
            "Tested",
            "Automatic",
            "Gap, points [95%]",
            "Policy differs",
            "Action differs",
        ],
        grades,
    )

    def quantity(t, target, key):
        return int(summary[t, target][key])

    rows = []
    for task, label in {**TASK_NAMES, "all": "All histories"}.items():
        rows.append(
            (
                label,
                quantity(task, "queue", "targets"),
                quantity(task, "queue", "disputed"),
                f"{quantity(task, 'requests', 'fixed'):,}",
                f"{quantity(task, 'queue', 'fixed'):,}",
                f"{quantity(task, 'queue', 'upper'):,}",
                quantity(task, "queue", "strict"),
            )
        )
    audits = grid(
        [
            "Task",
            "Queues",
            "Disputed",
            "Separate lists",
            "Shared list",
            "Adaptive",
            "Strict saving",
        ],
        rows,
    )
    return f"""
    <section class="panel"><h2>What did validation change?</h2>
    <p>Compare the same proposal rule with and without a validation test. Rounds updates the policy over time. Pooled fits once to all earlier training requests. The tested procedure requires improvement on separate development data. Automatic accepts the proposal as it stands.</p>
    {validation}
    <p class="foot">The gap is tested minus automatic accuracy. The last columns measure how often either the final policy or the later response differed. The first four tasks use random withdrawal with the top reader. Returning customers use the same account weighting as the dated study. These additional comparisons were made after the original study. Brackets give paired 95% intervals.</p></section>
    <section class="panel"><h2>How many judgments could be shared?</h2>
    <p>Consider twelve pending requests in each history at seed 11. Separate fixed lists can repeat the same judgment. A shared list asks once. An adaptive audit can also choose the next question after seeing a reply.</p>
    {audits}
    <p class="foot">Disputed counts queues with at least one unresolved request. The next three columns sum worst-case question counts across histories. Strict saving counts queues where adaptation improves on sharing a fixed list. These are mathematical bounds, verified to coincide on these queues. A previous decision from another history is never reused.</p></section>
    """


def chronology(folder):
    """The separate time window has different weighting and no seed axes."""
    report = json.loads((folder / "retail.json").read_text())
    c = report["counts"]
    estimates = {line["metric"]: line for line in load(folder, "retail")}
    policies = [
        ("Unadapted prior", "supervised"),
        ("Retain old policy", "retain"),
        ("Raw-history BM25", "bm25"),
        ("Product mode", "product_mode"),
        ("One-pass update", "one_pass"),
        ("First round only", "first_round"),
        ("Ungated pooled fit", "unvalidated"),
        ("Fixed proposer", "fixed_proposer"),
        ("One global rule", "fixed_harness"),
        ("Full feedback", "fresh"),
        ("Partial feedback", "consistent"),
    ]
    metrics = [
        ("Unique policy", "unique"),
        ("Identified answer", "known"),
        ("Unresolved", "ambiguous"),
        ("Explicitly declined", "decline"),
        ("Wrong value emitted", "incorrect_value"),
        ("No surviving source", "without_source"),
        ("Citation repair changed the policy", "citation_policy_error"),
        ("Citation repair changed the answer", "citation_action_error"),
        ("Tested-pair repair changed the policy", "tested_policy_error"),
        ("Tested-pair repair changed the answer", "tested_action_error"),
    ]

    def rate(name):
        return f"{100 * float(estimates[name]['mean']):.2f}%"

    def ci(name, signed=False):
        if name not in estimates:
            return "—"
        head, *limits = [100 * float(estimates[name][k]) for k in ("mean", "lo", "hi")]
        bounds = ", ".join(f"{n:+.2f}" if signed else f"{n:.2f}" for n in limits)
        label = f"{head:+.2f}" if signed else f"{head:.2f}%"
        return f"{label} <small>[{bounds}]</small>"

    def card(title, value, note):
        return f"<article><h3>{title}</h3><strong>{value}</strong><p>{note}</p></article>"

    cards = "".join(
        (
            card(
                "Returning accounts",
                f"{c['returning']:,}",
                f"Of {c['accounts']:,} eligible before the cutoff",
            ),
            card(
                "Identified",
                rate("known"),
                "All compatible policies give the same quantity or decline",
            ),
            card(
                "Task accuracy",
                rate("accuracy_consistent"),
                "Partial feedback with unresolved requests counted as errors",
            ),
            card(
                "Replay errors",
                f"{c['contradictions']:,}",
                f"Among {c['known']:,} identified decisions across withdrawals",
            ),
        )
    )
    rows = [
        (label, ci("accuracy_" + name), ci("full_minus_" + name, True)) for label, name in policies
    ]
    confidence = grid(["Policy", "Accuracy [95%]", "Full minus policy, points [95%]"], rows)
    decisions = grid(["Measure", "Rate [95%]"], [(label, ci(name)) for label, name in metrics])
    kept = grid(
        ["Eligible prior successes", "Retained [95%]"],
        [
            ("Correct with full feedback, quantity still present", ci("retention")),
            ("Already identified and correct, quantity still present", ci("certified_retention")),
            (
                "Already identified and correct, same item and quantity still present",
                ci("item_retention"),
            ),
        ],
    )
    return f"""
    <div class="context"><b>Online Retail II · {c["later_items"]:,} later product requests</b>
    <span>Returning customers · observed order dates · simulated withdrawals</span></div>
    <section class="metrics">{cards}</section>
    <section class="panel"><h2>How well did past orders predict later quantities?</h2>
    <p>Given the selected product, the manager suggests the number of units ordered that day. Each intervention removes one earlier evidence day. Product mode picks the most frequent quantity for that product, falling back to the account’s overall mode.</p>
    {confidence}
    <p class="foot">A positive gap favors sequential adaptation with all validation labels. Brackets give paired 95% intervals over 5,000 resamples of returning accounts. Each account gets the same weight. No later order changes the policy.</p></section>
    <section class="panel"><h2>Which decisions could still be made?</h2>
    <p>Projecting onto the individual answer changed identification by {ci("gain", True)} percentage points relative to requiring a unique policy.</p>
    {decisions}
    <p class="foot">A replay error means a certified action disagrees with fresh full-feedback retraining. A wrong value disagrees with the actual quantity, even if every compatible policy agreed. The two repair shortcuts use full feedback and the surviving records at serving time.</p></section>
    <section class="panel"><h2>What counts as retaining an answer?</h2>
    <p>The same quantity can appear for different products. The last definition requires support for the same product.</p>{kept}
    <p class="foot">Each estimate divides the account-weighted share of retained successes by the corresponding eligible share. A dash denotes an unavailable comparison.</p></section>
    <section class="panel"><h2>Chronology and scope</h2>
    <p>December 2009 through November 2010 supplied earlier orders. Each triple of active days provided evidence, fitting requests and separate validation requests. Test items came from January through 9 December 2011. The first three qualifying days per returning account supplied {c["later_days"]:,} account-days. Reusing the same later items under each eligible withdrawal gave {c["repeated_decisions"]:,} paired decisions.</p>
    <p class="foot">The prior saw no retail data. Earlier activity from each returning account informed its local policy. These historical orders do not measure the causal effect of a live recommendation. No purchase was placed. The release contains no raw transactions.</p>
    <p class="foot">Data from D. Chen, Online Retail II, UCI, 2012, CC BY 4.0. DOI 10.24432/C5CG6D. See retail.csv and retail.json.<br>Pre-scoring digest <code>{report["training"]["result"]}</code></p></section>
    """


def build(folder):
    folder = Path(folder)
    numbers = {}
    for r in load(folder, "actions"):
        if r["reader"] == "qwen_enriched":
            continue
        key = "/".join(r[k] for k in ("task", "intervention", "reader", "method"))
        numbers[key] = {field: float(r[field]) if r[field] else None for field in COLUMNS}
    contrasts = {}
    for r in load(folder, "paired"):
        if r["reader"] == "qwen_enriched" or r["method"] != "fresh":
            continue
        key = "/".join(r[k] for k in ("task", "intervention", "reader", "reference"))
        contrasts[key] = [
            float(r["accuracy" + suffix])
            for suffix in ("", "_lo", "_hi", "_seed_min", "_seed_max")
        ]
    policies = {}
    for r in load(folder, "controllers"):
        if r["metric"] in (
            "retain_diff",
            "cited_diff",
            "tested_diff",
            "direct_diff",
            "ambiguous",
            "nonempty",
        ):
            key = "/".join(r[k] for k in ("task", "intervention", "metric"))
            policies[key] = [int(float(r["total"])), int(r["n"])]
    acquisition = {
        "/".join(r[k] for k in ("task", "intervention", "method", "budget")): float(r["spent"])
        for r in load(folder, "acquisition")
    }
    clock = {}
    for r in load(folder, "resources"):
        if (
            r["phase"] == "repair"
            and r["unit"] == "cpu_ms"
            and r["metric"] in ("query", "lists", "fresh", "suffix")
        ):
            clock["/".join(r[k] for k in ("task", "intervention", "metric"))] = float(r["mean"])
    checks = {}
    for name, key in (("reader-pairs", "measure"), ("diagnostics", "metric")):
        for r in load(folder, name):
            if name == "diagnostics" and (
                r["reference"] != "supervised" or r["metric"] != "useful_recall"
            ):
                continue
            checks["/".join([r["task"], r[key]])] = [
                float(r["rate" + suffix]) for suffix in ("", "_lo", "_hi")
            ]
    data = dict(
        checks=checks,
        names=TASK_NAMES,
        numbers=numbers,
        contrasts=contrasts,
        policies=policies,
        acquisition=acquisition,
        clock=clock,
        digest=json.loads((folder / "verification.json").read_bytes())["artifacts"]["adapt"][
            "logical"
        ],
    )
    package = Path(__file__).parent
    template = (package / "explorer.html").read_text()
    js = (package / "explorer.mjs").read_text()
    if any(
        template.count(k) != 1
        for k in ("DATA:HERE", "FUNCTIONS:HERE", "CHRONOLOGY:HERE", "COMPARISONS:HERE")
    ):
        raise ValueError("invalid explorer template")
    payload = json.dumps(
        data, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    if "<" in payload or ">" in payload:
        raise ValueError("unexpected markup in numeric table")
    return (
        template.replace("DATA:HERE", payload)
        .replace("FUNCTIONS:HERE", js)
        .replace("CHRONOLOGY:HERE", chronology(folder).strip())
        .replace("COMPARISONS:HERE", comparisons(folder).strip())
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=ROOT)
    p.add_argument("--output", type=Path, default=Path("downloads/evaluation.html"))
    args = p.parse_args()
    args.output.write_text(build(args.folder), encoding="utf8")
