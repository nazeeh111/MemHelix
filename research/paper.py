"""Build the manuscript tables from the same numerical receipts as the report."""

import json
from pathlib import Path

from .freeze import RESULTS, WEIGHTS, unpack

LABELS = {
    "env": "Untrained",
    "warm": "Supervised",
    "fixed": "Fixed harness",
    "recursive": "Recursive",
    "fixed_proposer": "Fixed ranker",
    "once": "One-shot",
    "memrsi": "MemRSI-R",
    "memrsi_all": "MemRSI-R, full replay",
    "memevolve": "MemEvolve-R",
    "reglos": "Reglos-R",
    "raw": "Raw overlap",
    "bm25": "BM25",
    "heuristic": "Compact rule",
    "full_alias": "Full + aliases",
    "promoted": "Gated",
    "direct": "Direct E4",
    "old": "Retain",
    "rebuild": "Rebuild",
    "selective": "Selective",
}
SERVICE = (
    "raw",
    "bm25",
    "heuristic",
    "full_alias",
    "env",
    "warm",
    "E0",
    "fixed",
    "memrsi",
    "memrsi_all",
    "memevolve",
    "reglos",
    "once",
    "fixed_proposer",
    "recursive",
)
PUBLIC = (
    "raw",
    "bm25",
    "env",
    "warm",
    "E0",
    "E1",
    "E2",
    "E3",
    "E4",
    "direct",
    "fixed",
    "promoted",
)


def pct(x):
    return "--" if x is None else f"{100 * x:.1f}"


def delta(x):
    return f"{100 * x:+.2f}" if abs(x) > 0.00005 else "0.00"


def interval(v):
    return f"[{100 * v['lo']:.2f}, {100 * v['hi']:.2f}]"


def table(headers, rows, breaks=(), size=r"\small", left=1):
    col = "@{\\extracolsep{\\fill}}" + "l" * left + "r" * (len(headers) - left) + "@{}"
    out = [
        r"\begin{center}",
        size,
        r"\setlength{\tabcolsep}{3pt}",
        r"\begin{tabular*}{\linewidth}{" + col + "}",
        r"\toprule",
        " & ".join(headers) + r" \\",
        r"\midrule",
    ]
    for i, row in enumerate(rows):
        if i in breaks:
            out.append(r"\midrule")
        assert len(row) == len(headers)
        out.append(" & ".join(map(str, row)) + r" \\")
    out.extend([r"\bottomrule", r"\end{tabular*}", r"\end{center}"])
    return "\n".join(out)


def plot(items):
    limit = max(10, int(max(max(abs(d["lo"]), abs(d["hi"])) for _, d in items) * 10 + 1) * 10)

    def x(t):
        return 235 + 100 * t * 95 / limit

    height = len(items) * 15 + 24
    out = [
        r"\begin{center}\footnotesize\setlength{\unitlength}{1pt}",
        rf"\begin{{picture}}(462,{height})",
    ]
    for pos in (-limit, 0, limit):
        xx = x(pos / 100)
        out.append(rf"\put({xx:.2f},16){{\color{{gray}}\line(0,1){{{height - 18}}}}}")
        out.append(rf"\put({xx:.2f},4){{\makebox(0,0){{\({pos}\)}}}}")
    for i, (name, d) in enumerate(items):
        yy = height - 9 - i * 15
        out.append(rf"\put(0,{yy}){{\makebox(0,0)[l]{{{name}}}}}")
        lo, hi, point = [x(d[k]) for k in ("lo", "hi", "mean")]
        if hi > lo:
            out.extend(
                [
                    rf"\put({lo:.2f},{yy}){{\line(1,0){{{hi - lo:.2f}}}}}",
                    rf"\put({lo:.2f},{yy - 2}){{\line(0,1){{4}}}}",
                    rf"\put({hi:.2f},{yy - 2}){{\line(0,1){{4}}}}",
                ]
            )
        out.append(rf"\put({point:.2f},{yy}){{\circle*{{4}}}}")
        out.append(
            rf"\put(345,{yy}){{\makebox(0,0)[l]{{\({delta(d['mean'])}\quad {interval(d)}\)}}}}"
        )
    return "\n".join(out + [r"\end{picture}\end{center}"])


def generate(data, folder=Path("paper")):
    parts = data["parts"]
    macros = {}

    def value(name, v):
        if name in macros:
            raise ValueError(name)
        macros[name] = str(v)

    def arm(part, name, scope="linear"):
        return parts[part]["arms"][scope + "/" + name]

    def effect(part, name, scope="linear", metric=None):
        return parts[part]["contrasts"][scope + "/" + name][metric or parts[part]["estimator"]]

    replay = json.loads((RESULTS / "teacher-replay.json").read_text())
    if replay["freeze"] != data["freeze"]:
        raise ValueError("teacher replay does not match the study")
    for field, name in (
        ("sessions", "TeacherSessions"),
        ("ADD", "TeacherAdds"),
        ("UPDATE", "TeacherUpdates"),
        ("displayed", "TeacherDisplayed"),
        ("remapped", "TeacherRemapped"),
        ("omissions", "TeacherOmissions"),
        ("nonzero_ADD", "TeacherChangedAdds"),
    ):
        value(name, replay["counts"][field])
    probes = replay["credit_unit_probes"]
    value("TeacherMixed", probes["mixed"]["sessions_with_questions"])
    value("TeacherMixedChanges", probes["mixed"]["changed_e2_e3"])
    value("TeacherPure", probes["add_only"]["sessions_with_questions"])

    reindex = json.loads((RESULTS / "reindex.json").read_text())
    repeat = json.loads((RESULTS / "retraining.json").read_text())
    if any(r["freeze"] != data["freeze"] for r in (reindex, repeat)):
        raise ValueError("supplementary checks do not match selection")
    value("RepeatStages", repeat["stages"])
    value("RepeatMatches", repeat["stages"] - len(repeat["differences"]))
    value("SameInputs", reindex["cases"])
    value("EqualCards", reindex["same_ordered_cards"])
    value("EqualCounts", reindex["same_counts"])
    value("EqualDelta", delta(reindex["selective_minus_full"]["utility"]["mean"]))

    m = "migration"
    rows, costs = [], []
    for condition in ("complete", "missing"):
        for mode in ("old", "selective", "rebuild"):
            a = arm(m, mode, condition)
            rows.append(
                [
                    "All" if condition == "complete" else "Eight expired",
                    LABELS[mode],
                    pct(a["retention"]["mean"]),
                    pct(a["later_retention"]["mean"]),
                    pct(a["rollback_retention"]["mean"]),
                    pct(a["score"]["mean"]),
                    pct(a["pooled"]["unsupported_rate"]),
                ]
            )
            t = a["ms"]
            costs.append(
                [
                    "All" if condition == "complete" else "Expired",
                    LABELS[mode],
                    f"{a['work']['rewritten']['mean']:.1f}",
                    f"{a['work']['decoded_bytes']['mean'] / 1024:.1f}",
                    "--" if mode == "old" else f"{t['wall']['median']:.2f}",
                    "--" if mode == "old" else f"{t['wall']['p95']:.2f}",
                    "--" if mode == "old" else f"{t['cpu']['median']:.2f}",
                    f"{t['serve']['median']:.2f}",
                    f"{t['serve']['p95']:.2f}",
                ]
            )
    value(
        "MigrationTable",
        table(
            ["Input", "Policy", "At switch", "Later", "Rollback", "Utility", "Unsup."],
            rows,
            [3],
            left=2,
        ),
    )
    value(
        "SwitchCost",
        table(
            ["Input", "Policy", "Writes", "KiB", "p50", "p95", "CPU", "Read", "p95"],
            costs,
            [3],
            size=r"\footnotesize",
            left=2,
        ),
    )
    for scope, prefix in (("complete", "Complete"), ("missing", "Missing")):
        d = effect(m, "rebuild", scope)
        value(prefix + "Delta", delta(d["mean"]))
        value(prefix + "CI", interval(d))
    ma = parts[m]["arms"]
    for k, label in (
        ("absent_ids", "WithdrawalChecks"),
        ("absent_terms", "TermChecks"),
        ("verified_corrections", "CorrectionChecks"),
    ):
        value(label, f"{sum(a['integrity'][k] for a in ma.values()):,}")
    value(
        "BankCount", f"{sum(a['score']['seeds'] * a['score']['histories'] for a in ma.values()):,}"
    )
    value("MissingRet", delta(effect(m, "rebuild", "missing", "retention")["mean"]))
    value("MissingRetCI", interval(effect(m, "rebuild", "missing", "retention")))
    value("KeepDelta", delta(effect(m, "old", "missing")["mean"]))
    value("KeepCI", interval(effect(m, "old", "missing")))
    v = arm(m, "selective", "complete")
    value("Useful", f"{v['prefix']['useful']:,}")
    value("Reused", f"{v['work']['reused']['mean']:.1f}")
    value("SwitchRows", f"{v['work']['scanned']['mean']:.0f}")
    for k, label in (
        ("raw_bytes", "Raw"),
        ("evidence_bytes", "Ev"),
        ("posting_payload_bytes", "Post"),
        ("model_bytes", "Policy"),
        ("database_bytes", "Db"),
    ):
        value(label + "KiB", f"{v['final'][k]['mean'] / 1024:.1f}")
    value("RollMs", f"{v['ms']['rollback']['median']:.2f}")
    value("Nserve", f"{sum(a['ms']['serve']['n'] for a in ma.values()):,}")

    rows = []
    for name in SERVICE:
        a = arm("service", name)
        rows.append(
            [
                LABELS.get(name, name),
                pct(a["macro"]["answer_accuracy"]),
                pct(a["macro"]["success"]),
                pct(a["pooled"]["unsupported_rate"]),
                pct(a["pooled"]["false_abstention"]),
                pct(a["score"]["mean"]),
                pct(arm("shift", name)["score"]["mean"]),
                pct(arm("service", name, "quadratic")["score"]["mean"]),
            ]
        )
    value(
        "ServiceTable",
        table(
            ["Manager", "Ans.", "Act.", "Unsup.", "Miss", "Joint", "Shift", "Reader B"],
            rows,
            [4, 7, 12],
            size=r"\footnotesize",
        ),
    )
    value(
        "ContrastPlot",
        plot(
            [
                ("Fixed harness", effect("service", "fixed")),
                ("Fixed ranker", effect("service", "fixed_proposer")),
                ("One-shot", effect("service", "once")),
                ("Full + aliases", effect("service", "full_alias")),
                ("Reglos-R", effect("service", "reglos")),
                ("BM25", effect("service", "bm25")),
            ]
        ),
    )
    for part, pref, name in (
        ("service", "Main", "recursive"),
        ("shift", "Shift", "recursive"),
        ("gallery", "Gallery", "promoted"),
        ("locomo", "Loco", "promoted"),
    ):
        a = arm(part, name)
        value(pref + "Mean", f"{100 * a['score']['mean']:.2f}")
        value(pref + "CI", interval(a["score"]))
        value(pref + "Seed", f"{100 * a['score']['seed_sd']:.2f}")
        value(pref + "Hist", f"{100 * a['score']['history_sd']:.2f}")
        value(pref + "Bm", f"{100 * arm(part, 'bm25')['score']['mean']:.2f}")
        value(pref + "VsBm", interval(effect(part, "bm25")))
        for k, n in (
            ("correct", "OK"),
            ("n", "N"),
            ("unsupported", "Bad"),
            ("responded", "Resp"),
            ("false_abstain", "Skip"),
            ("refused", "Refuse"),
            ("negative", "Negative"),
            ("error_retrieval", "Retrieval"),
            ("error_extraction", "Extraction"),
            ("error_wrong_source", "Wrong"),
            ("error_abstained", "Decline"),
        ):
            value(pref + n, f"{a['pooled'].get(k, 0):,}")
    value(
        "PublicAbstract",
        r"On four held-out Mem-Gallery histories the promoted reconstruction scored "
        + macros["GalleryMean"]
        + " token-F1 points versus "
        + macros["GalleryBm"]
        + " for BM25.",
    )
    rows = []
    for name in PUBLIC:
        a, b = arm("gallery", name), arm("locomo", name)
        rows.append(
            [
                LABELS.get(name, name),
                pct(a["score"]["mean"]),
                pct(a["pooled"]["hit3"]),
                pct(arm("gallery", name, "quadratic")["score"]["mean"]),
                pct(b["score"]["mean"]),
                pct(b["pooled"]["hit3"]),
                pct(b["pooled"]["refusal"]),
                pct(arm("locomo", name, "quadratic")["score"]["mean"]),
            ]
        )
    value(
        "PublicTable",
        table(
            ["Stage", "G-F1", "G-hit", "G-B", "L-F1", "L-hit", "L-ref.", "L-B"],
            rows,
            [2, 5, 9],
            size=r"\small",
        ),
    )
    for part, prefix in (("gallery", "Gallery"), ("locomo", "Loco")):
        for name, n in (("E0", "Initial"), ("fixed", "Fixed"), ("direct", "Direct")):
            value(prefix + "Vs" + n, delta(effect(part, name)["mean"]))
            value(prefix + "Vs" + n + "CI", interval(effect(part, name)))
    rows = []
    for part in ("service", "shift"):
        for reader in ("linear", "quadratic"):
            a = arm(part, "recursive", reader)
            pre, post, pend = [a["delivery"][k] for k in ("before", "after", "still_pending")]
            rows.append(
                [
                    "Original" if part == "service" else "Shifted",
                    "A" if reader == "linear" else "B",
                    pct(pre["responded"] / pre["n"]),
                    pct(post["success"]),
                    pct(pend["responded"] / pend["n"]),
                    pct(a["pooled"]["refusal"]),
                    pct(a["pooled"]["hit3"]),
                ]
            )
    value(
        "DeliveryTable",
        table(
            ["Task", "Reader", "Early action", "On receipt", "Pending", "Refusal", "Hit"],
            rows,
            [2],
            left=2,
        ),
    )
    for scope, prefix in (("stable", "Stable"), ("switching", "Drift")):
        for name, key in (("frozen", "Base"), ("online", "Adapt")):
            a = arm("online", name, scope)
            value(prefix + key, pct(a["score"]["mean"]))
            value(prefix + key + "Late", pct(2 * a["pooled"]["second"] / a["pooled"]["n"]))
        value(prefix + "CI", interval(effect("online", "frozen", scope)))
    rows = []
    for label, section in (("Public fitting", "gallery"), ("Service fitting", "service")):
        v = data["training"][section]
        c = v["counts"]
        rows.append(
            [
                label,
                f"{c['sft_updates']:,}",
                f"{c['updates'] - c['sft_updates']:,}",
                f"{c['head_updates']:,}",
                f"{c['rollouts']:,}",
                f"{c['replays']:,}",
                f"{v['process']['cpu_s']:.1f}",
                f"{v['process']['wall_s'] / 60:.1f}",
            ]
        )
    value(
        "FitTable",
        table(
            ["Track", "SFT", "RL", "Head", "Samples", "Replays", "CPU s", "Min"],
            rows,
            size=r"\footnotesize",
        ),
    )
    for k, code, scale in (("EvalCpu", "cpu_s", 1), ("EvalWall", "wall_s", 60)):
        total = sum(v["cost"][code] + v["cost"]["setup"][code] for v in parts.values())
        value(k, f"{total / scale:.1f}")
    peak = max(
        [v["cost"]["peak_rss_bytes"] for v in parts.values()]
        + [v["process"]["peak_rss_bytes"] for v in data["training"].values()]
    )
    value("Peak", f"{peak / 2**20:.1f}")
    value("ActiveGroups", f"{data['training']['service']['counts']['active']:,}")
    value("NGroup", f"{data['training']['service']['counts']['groups']:,}")
    value("CheckpointCount", len(unpack(WEIGHTS)))
    value("LocoSilence", f"{100 * arm('locomo', 'promoted')['always_decline']['mean']:.2f}")
    value("LocoPositive", f"{100 * arm('locomo', 'promoted')['positive_f1']['mean']:.2f}")
    value("LocoBmPositive", f"{100 * arm('locomo', 'bm25')['positive_f1']['mean']:.2f}")
    value("Freeze", data["freeze"][:16])
    (folder / "values.tex").write_text(
        "% Generated from results/summary.json by research.paper\n"
        + "".join("\\newcommand{\\" + key + "}{" + v + "}\n" for key, v in macros.items())
    )


if __name__ == "__main__":
    generate(json.loads((RESULTS / "summary.json").read_text()))
