"""Render numbered manuscript quantities from the paired outcome tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .check import ROOT
from .data import PENDING, SEEDS, TEST, N
from .report import load

NAMES = {"clinc": "CLINC", "bank": "Banking", "sgd": "SGD", "studio": "Orders"}
INTERVENTION = {"random": "Random", "uncited": "Uncited", "influence": "Influential"}


def percent(value, places=1):
    return "--" if value == "" else f"{float(value) * 100:.{places}f}"


def signed(value, places=1):
    if value == "":
        return "--"
    x = float(value) * 100
    if abs(x) < 0.5 * 10 ** (-places):
        x = 0.0
    return f"{x:+.{places}f}" if x else f"{0:.{places}f}"


def interval(record, key, *, signed_values=False, places=1, multiplier=100):
    def fmt(v, p):
        if multiplier == 1:
            return f"{float(v):.{p}f}"
        return signed(v, p) if signed_values else percent(v, p)

    if record[key] == "":
        return "--"
    estimate, lo, hi = [fmt(record[key + k], places) for k in ("", "_lo", "_hi")]
    return rf"\({estimate}\;[{lo},{hi}]\)"


def row(*cells):
    return " & ".join(map(str, cells)) + r" \\"


def records(folder, name, index):
    items = load(folder, name)
    data = {tuple(r[k] for k in index): r for r in items}
    if len(data) != len(items):
        raise ValueError(f"nonunique keys in {name}")
    return data


class Article:
    def __init__(self, folder):
        self.folder = folder
        self.out = {}
        pair = ("task", "intervention")
        self.actions = records(folder, "actions", (*pair, "reader", "method"))
        self.pairs = records(folder, "paired", (*pair, "reader", "method", "reference"))
        self.ctrl = records(folder, "controllers", (*pair, "metric"))
        self.pending = records(folder, "pending", (*pair, "method"))
        self.budget = records(folder, "structure", (*pair, "target", "metric"))
        self.acq = records(folder, "acquisition", (*pair, "method", "budget"))
        self.resources = records(folder, "resources", (*pair, "phase", "metric", "unit"))
        self.verify = json.loads((folder / "verification.json").read_bytes())
        self.phase = json.loads((folder / "phases.json").read_bytes())

    def action(self, task, method="consistent", case="random", reader="first"):
        return self.actions[task, case, reader, method]

    def add(self, key, value):
        if key in self.out:
            raise ValueError(f"duplicate macro {key}")
        if isinstance(value, (list, tuple)):
            value = "\n".join(value)
        self.out[key] = str(value)

    def counts(self):
        files = self.verify["artifacts"]
        c = self.verify["counts"]
        self.add("Runs", f"{c['runs']:,}")
        self.add("Withdrawals", f"{c['interventions']:,}")
        self.add("RefMatches", f"{c['paired_replays']:,}")
        self.add("RowsSeen", f"{c['delayed_rows']:,}")
        self.add("VisitedSets", f"{c['policy_sets_checked']:,}")
        self.add("VerifiedPairs", f"{c['opposed_witness_pairs']:,}")
        self.add("TotalActions", f"{self.verify['scoring']['reader_queries']:,}")
        self.add("TotalIdentified", f"{self.verify['scoring']['identified']:,}")
        self.add("ReaderCalls", f"{self.phase['reader']['inference_calls']:,}")
        self.add("ReaderTokens", f"{self.phase['reader']['prompt_tokens']:,}")
        self.add("FitDigest", files["adapt"]["logical"][:12])
        self.add("EvalDigest", files["score"]["logical"][:12])
        self.add("ModelDigest", files["reader"]["logical"][:12])
        self.add(
            "TreeRows",
            [
                row(r["depth"], r["arms"], r["fixed"], r["structural_upper"], f"{r['pairs']:,}")
                for r in json.loads((self.folder / "tree.json").read_bytes())
            ],
        )

    def primary(self):
        rates = []
        stale = []
        repair = []
        all_pre = all_post = 0
        for task in N:
            prefix = task, "random", "first"
            unique = self.action(task, "unique_policy")
            certain = self.action(task)
            diff = self.pairs[(*prefix, "consistent", "unique_policy")]
            rates.append(
                row(
                    NAMES[task],
                    percent(unique["coverage"]),
                    percent(certain["coverage"]),
                    interval(diff, "coverage", places=2),
                    percent(certain["among_identified"]),
                    percent(int(certain["declined"]) / int(certain["n"])),
                )
            )
            all_pre += int(unique["definite"])
            all_post += int(certain["definite"])

            def ctl(key):
                return self.ctrl[task, "random", key]

            stale.append(
                row(
                    NAMES[task],
                    percent(ctl("retain_diff")["mean"]),
                    percent(ctl("direct_diff")["mean"]),
                    interval(ctl("cited_diff"), "mean"),
                    percent(ctl("tested_diff")["mean"]),
                    percent(self.action(task, "cited")["disagreement"], 2),
                )
            )
            for name in ("influence", "uncited"):

                def item(key):
                    return self.ctrl[task, name, key]["mean"]

                repair.append(
                    row(
                        NAMES[task],
                        INTERVENTION[name],
                        f"{float(item('removed')):.1f}",
                        percent(item("nonempty"), 0),
                        percent(item("cited_diff")),
                        percent(item("tested_diff")),
                        percent(item("cited_excludes")),
                        percent(self.action(task, "cited", name)["disagreement"], 2),
                    )
                )
        self.add("IdentificationRows", rates)
        self.add("StaleRows", stale)
        self.add("StressRows", repair)
        self.add("PrimaryCases", f"{sum(N.values()) * TEST * len(SEEDS):,}")
        self.add("PrimaryExtra", f"{all_post - all_pre:,}")
        self.add("PrimaryKnown", f"{all_post:,}")
        self.add("PrimaryOld", f"{all_pre:,}")
        self.add("PrimaryWrong", f"{sum(int(self.action(t)['wrong_value']) for t in N):,}")
        self.add(
            "PrimaryStillWrong",
            f"{sum(int(self.action(t)['definite']) - int(self.action(t)['correct']) for t in N):,}",
        )
        self.add(
            "UncitedChanged",
            int(sum(float(self.ctrl[t, "uncited", "cited_diff"]["total"]) for t in N)),
        )
        self.add(
            "UncitedNonempty",
            int(sum(float(self.ctrl[t, "uncited", "nonempty"]["total"]) for t in N)),
        )
        self.add(
            "CitedChanged",
            int(sum(float(self.ctrl[t, "random", "cited_diff"]["total"]) for t in N)),
        )
        self.add(
            "TestedChanged",
            int(sum(float(self.ctrl[t, "random", "tested_diff"]["total"]) for t in N)),
        )
        self.add(
            "PessimisticWrong",
            f"{sum(int(self.action(t, 'cautious')['wrong_replay']) for t in N):,}",
        )
        self.add(
            "OptimisticWrong",
            f"{sum(int(self.action(t, 'optimistic')['wrong_replay']) for t in N):,}",
        )
        self.add(
            "CommonWrong",
            f"{sum(int(self.action(t, 'partial_cited')['wrong_replay']) for t in N):,}",
        )

        def total(metric):
            return sum(int(float(self.ctrl[t, "random", metric]["total"])) for t in N)

        for name, column in [
            ("UnknownTotal", "unknown"),
            ("RawTotal", "raw_disagreement"),
            ("UncertainTotal", "uncertain_disagreement"),
            ("FixedTotal", "fixed"),
        ]:
            self.add(name, f"{total(column):,}")
        self.add("Eliminated", total("uncertain_disagreement") - total("fixed"))

    def quality(self):
        methods = [
            "bm25",
            "supervised",
            "fixed_harness",
            "fixed_proposer",
            "one_pass",
            "ridge",
            "fresh",
            "consistent",
        ]
        baseline = []
        quality = []
        learning = []
        for t in N:
            baseline.append(
                row(NAMES[t], *[percent(self.action(t, k)["accuracy"]) for k in methods])
            )
            delta = self.pairs[t, "random", "first", "fresh", "supervised"]
            one = self.pairs[t, "random", "first", "fresh", "one_pass"]
            initial = self.pairs[t, "random", "first", "fresh", "fixed_proposer"]
            learning.append(
                row(
                    NAMES[t],
                    interval(delta, "accuracy", signed_values=True, places=2),
                    interval(one, "accuracy", signed_values=True, places=2),
                    interval(initial, "accuracy", signed_values=True, places=2),
                )
            )
            for k, name in (("fresh", "Full"), ("consistent", "Partial")):
                a = self.action(t, k)
                quality.append(
                    row(
                        NAMES[t],
                        name,
                        percent(a["useful_recall"]),
                        percent(a["retention"]),
                        percent(a["precision"]),
                        percent(a["false_recall_rate"]),
                        percent(int(a["declined"]) / int(a["n"])),
                        percent(int(a["ambiguous"]) / int(a["n"])),
                    )
                )
        self.add("LearningRows", baseline)
        self.add("QualityRows", quality)
        self.add("GainRows", learning)
        self.add(
            "MissingSource",
            sum(int(self.action(t, k)["no_source"]) for t in N for k in ("fresh", "consistent")),
        )
        self.add("CorrectValue", sum(int(self.action(t)["useful"]) for t in N))
        self.add("AvailableKept", f"{sum(int(self.action(t)['kept']) for t in N):,}")
        self.add("EligibleKept", f"{sum(int(self.action(t)['kept_base']) for t in N):,}")

    def questioning(self):
        baseline = []
        benefits = []
        for t in N:

            def v(k):
                return percent(self.action(t, k)["coverage"])

            baseline.append(
                row(
                    NAMES[t],
                    v("consistent"),
                    v("uniform_4"),
                    v("disagreement_4"),
                    v("new_4"),
                    v("margin_4"),
                    v("essential_4"),
                    v("one_step_4"),
                    v("terminal_4"),
                )
            )
            k = "terminal_4"
            inc = self.pairs[t, "random", "first", k, "disagreement_4"]
            benefits.append(
                row(
                    NAMES[t],
                    percent(self.action(t, "quarter")["coverage"]),
                    v("terminal_1"),
                    v("terminal_2"),
                    v("terminal_4"),
                    interval(inc, "coverage", signed_values=True, places=2),
                    f"{float(self.acq[t, 'random', 'terminal', '4']['spent']):.2f}",
                )
            )
        self.add("AuditRows", baseline)
        self.add("AuditCurve", benefits)
        bounds = []
        realized = []
        for t in N:

            def s(key):
                return self.budget[t, "random", "pending", key]

            def first(key):
                return self.budget[t, "random", "first", key]

            bounds.append(
                row(
                    NAMES[t],
                    s("fixed")["n"],
                    int(float(s("tree")["total"])),
                    int(float(s("exact")["total"])),
                    int(float(s("strict")["total"])),
                    f"{float(s('fixed')['mean']):.2f}",
                    f"{float(s('upper')['mean']):.2f}",
                )
            )
            k = self.pending[t, "random", "disagreement"]

            def mean(name):
                return f"{float(self.pending[t, 'random', name]['mean']):.2f}"

            realized.append(
                row(
                    NAMES[t],
                    k["eligible"],
                    mean("untargeted"),
                    mean("disagreement"),
                    mean("essential"),
                    mean("terminal"),
                    mean("minimax"),
                    first("used")["n"],
                    f"{float(first('used')['mean']):.2f}",
                )
            )
        self.add("StructuralRows", bounds)
        self.add("ObservedAudit", realized)
        for name, field in [
            ("NumStrict", "strict"),
            ("NumExact", "exact"),
            ("NumReadOnce", "tree"),
        ]:
            self.add(
                name,
                int(sum(float(self.budget[t, "random", "pending", field]["total"]) for t in N)),
            )
        self.add(
            "Disputed", sum(int(self.budget[t, "random", "pending", "fixed"]["n"]) for t in N)
        )
        self.add("PracticeQueries", f"{sum(N.values()) * PENDING:,}")
        self.add("NumFirst", sum(int(self.budget[t, "random", "first", "used"]["n"]) for t in N))
        self.add(
            "NumBothExact",
            sum(int(float(self.budget[t, "random", "first", "exact"]["total"])) for t in N),
        )
        self.add(
            "NumGeneric",
            sum(
                int(float(self.budget[t, "random", "first", "bounded_exact"]["total"])) for t in N
            ),
        )

    def transfer(self):
        body = []
        for t in N:
            for name, key in [("Top", "first"), ("Vote", "plurality"), ("Qwen", "qwen")]:

                def method(k):
                    return self.action(t, k, reader=key)

                post = method("fresh")
                cut = method("consistent")
                diff = self.pairs[t, "random", key, "fresh", "supervised"]
                body.append(
                    row(
                        NAMES[t],
                        name,
                        f"{int(post['n']):,}",
                        percent(method("supervised")["accuracy"]),
                        percent(post["accuracy"]),
                        interval(diff, "accuracy", signed_values=True),
                        percent(cut["coverage"]),
                        percent(cut["accuracy"]),
                    )
                )
        self.add("TransferRows", body)
        for reader, name in (("qwen", "Neural"), ("qwen_enriched", "Enriched")):
            rows = [self.action(t, reader=reader) for t in N]
            self.add(name + "N", sum(int(v["n"]) for v in rows))
            self.add(name + "Definite", sum(int(v["definite"]) for v in rows))
            self.add(name + "Correct", sum(int(v["correct"]) for v in rows))

    def diagnostics(self):
        diagnostic = records(self.folder, "diagnostics", ("task", "reference", "metric"))
        transfers = records(self.folder, "reader-pairs", ("task", "measure"))
        outcomes = []
        readers = []
        for task in N:

            def gap(reference, metric="accuracy"):
                return interval(
                    diagnostic[task, reference, metric], "rate", signed_values=True, places=2
                )

            def difference(metric):
                value = int(diagnostic[task, "supervised", metric]["difference"])
                return rf"\({value:+,}\)" if value else "0"

            outcomes.append(
                row(
                    NAMES[task],
                    difference("value_contribution"),
                    difference("decline_contribution"),
                    gap("supervised", "useful_recall"),
                    gap("first_round"),
                    gap("unvalidated"),
                )
            )

            def reader_diff(key):
                return interval(transfers[task, key], "rate", signed_values=True)

            readers.append(
                row(
                    NAMES[task],
                    transfers[task, "top_full"]["queries"],
                    percent(transfers[task, "top_full"]["rate"]),
                    percent(transfers[task, "qwen_full"]["rate"]),
                    reader_diff("reader_change"),
                    reader_diff("gain_change"),
                )
            )
        self.add("BreakdownRows", outcomes)
        self.add("MatchedReaders", readers)

    def costs(self):
        compute = []
        footprint = []
        for t in N:

            def amount(name, key="mean"):
                return float(self.resources[t, "random", "repair", name, "cpu_ms"][key])

            def base(name):
                return float(self.resources[t, "before", "adapt", name, "bytes"]["mean"]) / 1024

            def elapsed(name):
                return float(self.resources[t, "random", "score", name, "cpu_ms"]["mean"])

            lists = float(self.ctrl[t, "random", "lists_lists"]["mean"])
            all_lists = float(self.ctrl[t, "random", "fresh_lists"]["mean"])
            compute.append(
                row(
                    NAMES[t],
                    *[f"{amount(a):.2f}" for a in ("fresh", "suffix", "query", "lists")],
                    percent(lists / all_lists),
                    f"{elapsed('recompile'):.2f}",
                    f"{elapsed('migration'):.2f}",
                )
            )
            med = float(
                self.resources[t, "random", "score", "serve_per_query", "cpu_us"]["median"]
            )
            tail = float(self.resources[t, "random", "score", "serve_per_query", "cpu_us"]["p95"])
            footprint.append(
                row(
                    NAMES[t],
                    *[
                        f"{base(a):.1f}"
                        for a in (
                            "input_json",
                            "list_json",
                            "query_reverse_alone",
                            "list_reverse_alone",
                        )
                    ],
                    f"{base('index'):.0f}",
                    f"{med:.1f}",
                    f"{tail:.1f}",
                )
            )
        self.add("WorkRows", compute)
        self.add("FootprintRows", footprint)
        phases = []
        initial = json.loads((self.folder / "initialization.json").read_bytes())
        phases.append(row("Prior", 1, f"{initial['cpu']:.2f}", f"{initial['wall']:.1f}", "--"))
        for key, name in [
            ("adapt", "Adapt and compare"),
            ("structure", "Budget study"),
            ("score", "Two readers"),
            ("reader", "Language reader"),
        ]:
            info = self.phase[key]
            groups = info.get("workers", 1)
            main = (
                info.get("coordinator_cpu", 0)
                + info.get("child_inference_cpu_s", 0)
                + info.get("child_load_cpu_s", 0)
            )
            cpu = info["cpu"] if key == "structure" else main + info["summed_job_cpu_s"]
            wall = info["wall"] if key == "structure" else info["phase_wall"]
            maximum = max(
                info.get("peak", 0),
                info.get("max_job_process_rss_bytes", 0),
                info.get("child_peak_rss_bytes", 0),
            )
            phases.append(
                row(
                    name,
                    groups,
                    f"{cpu:,.1f}",
                    f"{wall:,.0f}",
                    f"{maximum / 2**20:,.0f}" if maximum else "--",
                )
            )
        self.add("PhaseRows", phases)
        self.add("ReaderCpu", f"{self.phase['reader']['child_inference_cpu_s']:,.0f}")
        self.add("ReaderMemory", f"{self.phase['reader']['child_peak_rss_bytes'] / 2**20:.0f}")
        self.add(
            "ServiceRows",
            [
                row(
                    q["sources"],
                    q["lessons"],
                    q["rounds"],
                    f"{q['before_bytes'] / 1024:.0f}",
                    f"{q['measurements']['serve']['cpu_ms']['p95']:.3f}",
                    f"{q['measurements']['withdraw']['cpu_ms']['mean']:.2f}",
                    f"{q['measurements']['rebuild']['cpu_ms']['mean']:.2f}",
                    f"{q['measurements']['reopen']['cpu_ms']['mean']:.2f}",
                )
                for q in json.loads((self.folder / "profile.json").read_bytes())
            ],
        )

    def outcomes_figure(self):
        # Native vector bars. All three columns refer to the same population.
        lines = []
        for task, y in zip(N, (60, 44, 28, 12), strict=True):
            r = self.action(task)
            n = int(r["n"])
            right = int(r["correct"])
            wrong = int(r["definite"]) - right
            missing = int(r["ambiguous"])
            if right + wrong + missing != n:
                raise ValueError("decision partition")
            a = 218 * right / n
            b = 218 * wrong / n
            lines.extend(
                (
                    rf"\put(0,{y}){{\makebox(0,0)[l]{{{NAMES[task]}}}}}",
                    rf"\put(65,{y - 4}){{\pdfliteral{{q 0.18 g 0 0 {a:.3f} 8 re f 0.65 g {a:.3f} 0 {b:.3f} 8 re f 0.1 G 0.4 w 0 0 218 8 re S Q}}}}",
                    *(
                        rf"\put({x},{y}){{\makebox(0,0)[r]{{{percent(v / n)}}}}}"
                        for x, v in zip((333, 380, 439), (right, wrong, missing), strict=True)
                    ),
                )
            )
        self.add("OutcomeGraphic", lines)

    def compilers(self):
        from statistics import median

        from . import compiler, seal

        base = seal.unpack(self.folder / "compiler-synthetic.json.gz")
        observed = seal.unpack(self.folder / "compiler-training.json.gz")
        compiler.verify(base, "synthetic")
        compiler.verify(observed, "training")
        check = json.loads((self.folder / "compiler-check.json").read_bytes())
        for key, field in [
            ("SimulatedGraphs", "generated_histories"),
            ("WitnessChecks", "direct_witness_checks"),
            ("SuffixChecks", "suffix_pairs"),
            ("SimulatedGates", "three_coordinate_pairs"),
        ]:
            self.add(key, f"{check[field]:,}")
        self.add("GeneratedThresholds", f"{check['tables']['arity_3']['input_gates']:,}")
        self.add("DistinctThresholds", f"{check['tables']['arity_3']['distinct_functions']:,}")
        body = []
        for task, label, sizes in [
            ("wide", "Shared", (16, 32, 64, 128)),
            ("collapse", "Conjunction", (32, 128)),
            ("tree", "Tree", (4, 6, 7)),
        ]:
            for k in sizes:
                r = base["results"][f"{task}-{k}"]
                times = [
                    f"{r['clock'][name]['median_cpu_ms']:.2f}"
                    if name != "pairs" or not r["pair_cap"]
                    else "Cap"
                    for name in compiler.METHODS
                ]
                body.append(
                    row(
                        label,
                        k,
                        r["fixed"],
                        f"{r['ordered_cells']:,}",
                        r["distinct_splits"],
                        *times,
                    )
                )
        self.add("CompilerRows", body)
        largest = base["results"]["wide-128"]
        self.add("WideCells", f"{largest['ordered_cells']:,}")
        self.add("WideOrdered", f"{largest['clock']['ordered']['median_cpu_ms']:.2f}")
        self.add("WideRank", f"{largest['clock']['ranks']['median_cpu_ms']:.2f}")
        for family, label in [("policy", "Policy"), ("pending", "Pending")]:
            rows = [r[family] for r in observed["results"].values() if r[family] is not None]
            self.add(label + "Cases", len(rows))
            for alg, name in zip(compiler.METHODS, ["Paired", "Diagram", "Rank"], strict=True):
                self.add(
                    label + name, f"{median(r['clock'][alg]['median_cpu_ms'] for r in rows):.3f}"
                )
        for b, n in [(base, "Construct"), (observed, "Compare")]:
            self.add(n + "Cpu", f"{b['cost']['cpu']:.1f}")
            self.add(n + "Wall", f"{b['cost']['wall']:,.0f}")

    def batches(self):
        from . import batch, seal

        groups = records(self.folder, "batch", ("task", "intervention", "target"))
        estimates = records(self.folder, "queue", ("task", "intervention"))
        costs = seal.unpack(self.folder / batch.ARCHIVE)["cost"]
        self.add("QueueCpu", f"{costs['cpu']:.1f}")
        summary = []
        for case, label in INTERVENTION.items():
            for target, t in (
                ("controller", "Policy"),
                ("requests", "Single"),
                ("queue", "Queue"),
            ):
                r = groups["all", case, target]
                summary.append(
                    row(
                        label,
                        t,
                        r["disputed"],
                        r["structural_exact"],
                        r["with_degree"],
                        r["with_first"],
                        r["strict"],
                        f"{int(r['fixed']):,}",
                        f"{int(r['upper']):,}",
                    )
                )
        self.add("BatchRows", summary)
        estimates_by_task = []
        for task in N:
            r = estimates[task, "random"]
            estimates_by_task.append(
                row(
                    NAMES[task],
                    f"{float(r['separate']):.2f}",
                    f"{float(r['joint']):.2f}",
                    interval(r, "duplicates", places=2, multiplier=1),
                    f"{float(r['joint_upper']):.2f}",
                    interval(r, "minimum_saved", places=2, multiplier=1),
                )
            )
        self.add("BatchMeans", estimates_by_task)
        robust = records(self.folder, "queue-orders", ("task", "intervention", "orders", "metric"))
        extra = []
        for case, label in INTERVENTION.items():

            def study(key):
                return robust["all", case, "extra", key]

            proved = []
            for name in ("controller", "requests", "queue"):
                item = study(name + "_additional_exact")
                proved.append(item["total"] + "/" + item["denominator"])
            extra.append(
                row(
                    label,
                    *proved,
                    interval(study("duplicates"), "mean", places=2, multiplier=1),
                    interval(study("minimum_saved"), "mean", places=2, multiplier=1),
                )
            )
        self.add("ExtraQueueRows", extra)
        for name, field in (
            ("requests", "AllDisputes"),
            ("controller", "AllControllers"),
            ("queue", "AllQueues"),
        ):
            n = sum(
                int(robust["all", case, "all", name + "_with_first"]["denominator"])
                for case in INTERVENTION
            )
            solved = sum(
                int(robust["all", case, "all", name + "_with_degree"]["total"])
                for case in INTERVENTION
            )
            if n != solved:
                raise ValueError("unresolved targets in order analysis")
            self.add(field, f"{n:,}")
        self.add(
            "AllQueueGain",
            interval(
                robust["all", "random", "all", "minimum_saved"], "mean", places=2, multiplier=1
            ),
        )
        self.add(
            "AllQueueReuse",
            interval(robust["all", "random", "all", "duplicates"], "mean", places=2, multiplier=1),
        )

    def restrictions(self):
        from . import cubes

        archive = json.loads((self.folder / cubes.ARCHIVE).read_bytes())
        data = []
        masks = 0
        work = 0
        for r in archive["cases"]:
            task, h, seed, intervention = r["key"]
            depth = len(r["axes"])
            masks += 1 << depth
            work += cubes.verify(r, dict.fromkeys(r["targets"], depth))
            values = r["targets"]["controller"]["counts"]
            data.append(
                row(
                    NAMES[task],
                    h,
                    seed,
                    INTERVENTION[intervention],
                    depth,
                    len(r["targets"]),
                    r["method"].title(),
                    max(abs(a - b) for a, b in values),
                )
            )
        self.add("RestrictionRows", data)
        self.add("RestrictionMasks", f"{masks:,}")
        self.add("RestrictionWork", f"{work:,}")

    def validation(self):
        from . import gate_control, seal

        table = records(self.folder, "gate", ("task", "schedule", "metric"))
        body = []
        for task in (*N, "dated"):
            for schedule, label in (("sequential", "Rounds"), ("pooled", "Pooled")):

                def rate(key):
                    return table[task, schedule, key]

                body.append(
                    row(
                        NAMES.get(task, "Retail"),
                        label,
                        percent(rate("validated")["rate"], 2),
                        percent(rate("unconditional")["rate"], 2),
                        interval(rate("accuracy_gain"), "rate", signed_values=True, places=2),
                        percent(rate("policy_changed")["rate"], 1),
                        interval(rate("action_changed"), "rate", places=2),
                    )
                )
        self.add("ValidationRows", body)
        total_cpu = 0
        for which, label in (("primary", "Main"), ("dated", "Orders")):
            for phase in ("fit", "score"):
                result = seal.unpack(gate_control.file(self.folder, which, phase))
                total_cpu += result["cost"]["cpu"]
                self.add("Validation" + label + phase.title(), result["result"][:12])
        self.add("ValidationCpu", f"{total_cpu:,.1f}")

    def dated(self):
        cost = json.loads((self.folder / "retail.json").read_bytes())
        stats = records(self.folder, "retail", ("metric",))
        counts = cost["counts"]
        train = cost["training"]
        for name, field in [
            ("CustomerN", "accounts"),
            ("Returning", "returning"),
            ("RetailDays", "later_days"),
            ("RetailItems", "later_items"),
            ("Repeated", "repeated_decisions"),
            ("RetailKnown", "known"),
            ("RetailErrors", "definite_errors"),
            ("RetailMismatch", "contradictions"),
            ("ReturnCases", "retained_cases"),
            ("RetainedItem", "item_kept"),
            ("EligibleItem", "item_base"),
        ]:
            self.add(name, f"{counts[field]:,}")
        for name, field in [
            ("RetailFits", "lessons"),
            ("RetailSources", "sources"),
            ("DayCases", "withdrawals"),
        ]:
            self.add(name, f"{train[field]:,}")
        for label, metric in [
            ("RealUnique", "unique"),
            ("RealKnown", "known"),
            ("RealGain", "gain"),
            ("RealDecline", "decline"),
            ("RealWrong", "incorrect_value"),
            ("RealGap", "ambiguous"),
            ("RealCite", "citation_policy_error"),
            ("RealTest", "tested_policy_error"),
            ("RealCiteAction", "citation_action_error"),
            ("RealTestAction", "tested_action_error"),
            ("RealRetain", "retention"),
            ("RealMatched", "certified_retention"),
            ("RealItem", "item_retention"),
            ("RealCorrect", "accuracy_consistent"),
            ("RealFull", "accuracy_fresh"),
            ("RealPrior", "accuracy_supervised"),
            ("RealMode", "accuracy_product_mode"),
            ("VsMode", "full_minus_product_mode"),
            ("VsPrior", "full_minus_supervised"),
        ]:
            point = stats[metric,]
            self.add(label, percent(point["mean"], 2))
            self.add(
                label + "CI",
                rf"\({percent(point['mean'], 2)}\;[{percent(point['lo'], 2)},{percent(point['hi'], 2)}]\)",
            )
        rows = []
        for text, k in [
            ("Starting policy", "supervised"),
            ("BM25", "bm25"),
            ("Product mode", "product_mode"),
            ("Retain", "retain"),
            ("One pass", "one_pass"),
            ("First round", "first_round"),
            ("Ungated pooled fit", "unvalidated"),
            ("Fixed proposer", "fixed_proposer"),
            ("Global program", "fixed_harness"),
            ("Partial feedback", "consistent"),
            ("Full feedback", "fresh"),
        ]:
            p = stats["accuracy_" + k,]
            c = stats.get(("full_minus_" + k,))
            delta = (
                rf"\({signed(c['mean'], 2)}\;[{signed(c['lo'], 2)},{signed(c['hi'], 2)}]\)"
                if c
                else "--"
            )
            rows.append(
                row(
                    text,
                    rf"\({percent(p['mean'], 2)}\;[{percent(p['lo'], 2)},{percent(p['hi'], 2)}]\)",
                    delta,
                )
            )
        self.add("DatedRows", rows)
        for stage, tag in [("training_cost", "Fit"), ("scoring_cost", "Score")]:
            q = cost[stage]
            self.add("Real" + tag + "CPU", f"{q['cpu'] + q['jobs_cpu_s']:,.1f}")
            self.add("Real" + tag + "Wall", f"{q['wall']:,.0f}")
            self.add(
                "Real" + tag + "Peak", f"{max(q['peak'], q['worker_peak_bytes']) / 2**20:,.0f}"
            )

    def generate(self):
        self.counts()
        self.primary()
        self.outcomes_figure()
        self.compilers()
        self.dated()
        self.validation()
        self.batches()
        self.restrictions()
        self.quality()
        self.questioning()
        self.transfer()
        self.diagnostics()
        self.costs()
        return "% Generated from the public tables by study.tables.\n" + "".join(
            "\\newcommand{\\" + key + "}{" + value + "}\n" for key, value in self.out.items()
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=ROOT)
    p.add_argument("--out", type=Path, default=Path("paper/values.tex"))
    a = p.parse_args()
    a.out.write_text(Article(a.folder).generate(), encoding="utf8")


if __name__ == "__main__":
    main()
