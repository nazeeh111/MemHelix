"""Readable resource accounting from the recorded measurements. Does not run a model."""

import argparse
import json
from pathlib import Path

from .analysis import TASK_NAMES
from .compiler import verify
from .report import load
from .seal import unpack

MIB = 2**20


def table(header, rows):
    content = ["| " + " | ".join(header) + " |", "|---|" + "---:|" * (len(header) - 1)]
    for row in rows:
        if len(row) != len(header):
            raise ValueError("incomplete cost row")
        content.append("| " + " | ".join(str(k) for k in row) + " |")
    return "\n".join(content)


def profile_report(folder):
    results = []
    for name, label in [("profile", "Standalone"), ("profile-concurrent", "Concurrent")]:
        for trial in json.loads((folder / f"{name}.json").read_bytes()):
            m = trial["measurements"]

            def val(item, field="mean", unit="cpu_ms"):
                return f"{m[item][unit][field]:.3f}"

            results.append(
                [
                    label,
                    trial["sources"],
                    trial["before_bytes"] // 1024,
                    trial["after_bytes"] // 1024,
                    val("ingest_four"),
                    val("correct"),
                    val("withdraw"),
                    val("rollback"),
                    val("rebuild"),
                    val("reopen"),
                    val("serve", "p95"),
                    val("serve", "p95", "wall_ms"),
                ]
            )
    return table(
        [
            "Trial",
            "Rows",
            "KiB in",
            "KiB out",
            "Ingest 4",
            "Correct",
            "Withdraw",
            "Rollback",
            "Rebuild",
            "Reopen",
            "Read p95",
            "Wall p95",
        ],
        results,
    )


def generate(folder):
    def data(key):
        return json.loads((folder / f"{key}.json").read_bytes())

    phases = data("phases")
    reader = phases["reader"]
    initial = data("initialization")
    retail = data("retail")
    repeat = data("reader-repeat")
    jobs = []

    def add(label, cpu, wall, workers, peak=0):
        jobs.append(
            [label, workers, f"{cpu:,.2f}", f"{wall:,.1f}", f"{peak / MIB:,.1f}" if peak else "—"]
        )

    add("Supervised prior", initial["cpu"], initial["wall"], 1)
    for key, name in (
        ("adapt", "Adapt, repair and ablate"),
        ("structure", "Audit budgets"),
        ("score", "Two deterministic readers"),
        ("reader", "Frozen language reader"),
    ):
        p = phases[key]
        if key == "structure":
            add(name, p["cpu"], p["wall"], 1)
            continue
        cpu = sum(
            p.get(k, 0)
            for k in (
                "coordinator_cpu",
                "summed_job_cpu_s",
                "child_inference_cpu_s",
                "child_load_cpu_s",
            )
        )
        add(
            name,
            cpu,
            p["phase_wall"],
            p["workers"],
            max(p["peak"], p["max_job_process_rss_bytes"], p.get("child_peak_rss_bytes", 0)),
        )
    for phase, label in (
        ("synthetic", "Compiler, generated"),
        ("training", "Compiler, training histories"),
    ):
        blob = unpack(folder / f"compiler-{phase}.json.gz")
        verify(blob, phase)
        p = blob["cost"]
        add(label, p["cpu"], p["wall"], 1, p["peak"])
    for key, label in (
        ("training_cost", "Chronological fitting"),
        ("scoring_cost", "Chronological decisions"),
    ):
        p = retail[key]
        add(
            label,
            p["cpu"] + p["jobs_cpu_s"],
            p["wall"],
            p["workers"],
            max(p["worker_peak_bytes"], p["peak"]),
        )
    p = repeat["costs"]
    add(
        "Second decoder build, inference",
        p["python_cpu"] + p["reader_load_cpu"] + sum(x["cpu_s"] for x in p["inference"].values()),
        p["wall"],
        1,
        max(p["python_peak"], p["reader_peak"]),
    )
    matched = unpack(folder / "reader-pairs.json.gz")
    add(
        "Matched reader check, replay",
        matched["cpu_s"],
        matched["wall_s"],
        1,
        matched["peak_bytes"],
    )
    for which, name in (("primary", "four tasks"), ("dated", "dated orders")):
        for phase in ("fit", "score"):
            measurement = unpack(folder / f"gate-{which}-{phase}.json.gz")["cost"]
            add(
                f"Validation control, {name}, {phase}",
                measurement["cpu"],
                measurement["wall"],
                measurement["workers"],
                measurement["peak"],
            )
    together = unpack(folder / "batch.json.gz")["cost"]
    add("Joint audit, all targets", together["cpu"], together["wall"], 1, together["peak"])
    first_pass = data("batch-repeat")
    if (
        first_pass["result"] != unpack(folder / "batch.json.gz")["result"]
        or first_pass["cost"] != together
    ):
        raise ValueError("inconsistent queue repeat")
    for name, extra in (
        ("Joint audit, earlier pass", first_pass["prior_cost"]),
        ("Joint audit, extra orders", unpack(folder / "batch-orders.json.gz")["cost"]),
        ("Exhaustive parity witnesses", data("parity")["cost"]),
        ("All binary restrictions", data("restrictions")["cost"]),
    ):
        add(name, extra["cpu"], extra["wall"], extra.get("workers", 1), extra["peak"])
    resources = {
        (r["task"], r["intervention"], r["phase"], r["metric"], r["unit"]): r
        for r in load(folder, "resources")
    }
    training, performance, footprint = [], [], []
    for task, name in TASK_NAMES.items():

        def get(phase, metric, unit="cpu_ms", field="mean"):
            case = "before" if phase == "adapt" else "random"
            return float(resources[task, case, phase, metric, unit][field])

        def fmt(phase, metric, unit="cpu_ms", field="mean", denominator=1):
            return f"{get(phase, metric, unit, field) / denominator:,.2f}"

        training.append(
            [
                name,
                fmt("adapt", "log"),
                fmt("adapt", "train"),
                *(
                    fmt("repair", k)
                    for k in ("fresh", "suffix", "query", "lists", "coupled", "acquire_terminal")
                ),
            ]
        )
        performance.append(
            [
                name,
                fmt("score", "recompile"),
                fmt("score", "migration"),
                *(fmt("score", k, "items") for k in ("compiled", "reused", "removed")),
                *(fmt("score", "serve_per_query", "cpu_us", k) for k in ("median", "p95", "p99")),
                fmt("score", "serve_per_query", "wall_us", "p95"),
            ]
        )
        footprint.append(
            [
                name,
                *(
                    fmt("adapt", k, "bytes", denominator=1024)
                    for k in (
                        "input_json",
                        "list_json",
                        "query_reverse_alone",
                        "list_reverse_alone",
                    )
                ),
                f"{sum(get('adapt', k, 'bytes') for k in ('sources', 'lessons', 'index', 'observations', 'votes', 'reverse', 'dependencies')) / 1024:,.2f}",
                fmt("score", "active", "bytes", denominator=1024),
            ]
        )
    cal = []
    for phase in ("training_cost", "scoring_cost"):
        for k, v in sorted(retail[phase]["events"].items()):
            cal.append(
                [
                    k,
                    f"{v['n']:,}",
                    f"{v['cpu_ms'] / v['n']:.3f}",
                    f"{v['wall_ms'] / v['n']:.3f}",
                    f"{v['cpu_ms'] / 1000:.2f}",
                ]
            )
    numeric = sum(
        p.stat().st_size
        for p in folder.iterdir()
        if p.is_file() and p.suffix in (".json", ".gz", ".csv")
    )
    return f"""# What did it cost?

All reported model inference ran locally on CPU. There were no paid model requests. These are execution measurements, with no estimate for energy, hardware purchase, rental or human labeling. The [original write-policy pilot](../results/costs.md) has its own accounting.

## End-to-end measurements

{table(["Phase", "Workers", "CPU s", "Elapsed s", "Peak process MiB"], jobs)}

CPU includes recorded worker jobs, coordination and separately timed decoder calls and load. Elapsed time measures a phase, including waits. Phases ran concurrently. A process peak is the largest reported resident set of any single measured process. A dash means unmeasured. Build time, downloading, exploratory runs, document production, repeated smoke tests and statistical post-processing are outside these phase meters.

The main language-reader phase made {reader["inference_calls"]:,} forward calls on {reader["prompt_tokens"]:,} prompt tokens. Decoder inference used {reader["child_inference_cpu_s"]:,.1f} CPU seconds. The [rebuild check](reader-repeat.json) used {repeat["matched"]["calls"]} additional calls on {repeat["matched"]["prompt_tokens"]:,} tokens. The [matched subset](reader-pairs.csv) reused those original reader decisions and recomputed deterministic predictions. The [validation ablation](../docs/validation-control.md) used the same primary and dated input versions. Its separate replay, validation and scoring costs are included above. The [joint audit](../docs/batch.md) includes reconstructing all three training-only interventions and testing both separate and shared questions. Per-target timers in [batch.csv](batch.csv) include the structural comparison, the degree calculation and any one-step search. The outer verification also checks the union of the fixed sets. After stricter SDK input parsing, a [second complete run](batch-repeat.json) reproduced the first pass’s logical digest. The extra orders are the remaining four permutations. The [direct parity check](parity.json) runs on two generated examples. The [factored check](restrictions.json) reconstructs all eleven restrictions from training data and sums their parity counts round by round.

## Earlier histories and repair

{table(["Task", "Log", "Solve", "Fresh", "Suffix", "Query", "List", "Paired", "Ask"], training)}

Mean CPU milliseconds. Log includes indexing and scoring both fit and validation requests. Solve includes reachability and discovery of unresolved disagreements. Each repair column covers one uniform withdrawal from the same starting history. A preparatory copy is excluded from these isolated timers. Paired computes dependencies for the whole policy after repair. Ask is the terminal heuristic with a cap of four additional validation labels per history, stopping early when resolved. The full phase includes independent controls and verification.

## Serving the projection

{table(["Task", "Compile", "Migrate", "Rewritten", "Reused", "Removed", "p50", "p95", "p99", "Wall p95"], performance)}

Compile and Migrate are mean CPU milliseconds for fresh versus selective materialization of the serving index after uniform withdrawal. Rewritten, Reused and Removed count mean records. The final four columns are CPU and wall microseconds per deterministic query, measured after later inputs arrive. They exclude model decoding, storage transport and HTTP. Scoped orders and dialogue requests have much smaller eligible pools than unscoped intent queries.

## Storage

{table(["Task", "Input", "Lists", "Query map", "List map", "Learning", "Serving"], footprint)}

Mean KiB per history. Input and Lists are logical serialized bytes before withdrawal. Query map and List map are alternative reverse-link estimates in Python. Learning sums object sizes with shared references counted once across source and lesson records, index, observations, votes, reverse links and feedback dependencies. Serving estimates the compact index after withdrawal and before later ingestion. These are overlapping views of storage. Do not add the columns. The [input definitions](../docs/study.md) describe source transformations.

The distributed numerical files in this directory total {numeric:,} bytes, including both row-level receipts and derived summaries. The external model alone is 522,640,096 bytes. The shared account workbook is 45,622,278 bytes. The pinned intent files and dialogue train and test shards occupy 556,329,059 bytes in the reference checkout. Those input sizes exclude repository history, unused files and inference-engine sources. The model, workbook and corpora are not in this release.

## SQLite operations

{profile_report(folder)}

Each row uses a new workspace. In and out are allocated SQLite KiB before and after the edits. Operation times are CPU milliseconds. Ingest 4 adds a conversation, image, receipt and document. Each row includes 256 reads and one sample each of correction, withdrawal, rollback, rebuild and reopening. The last column is elapsed milliseconds at the 95th percentile of reads. Concurrent denotes the earlier trial while other study jobs were active. These small trials do not estimate throughput under production load.

## Dated order days

{table(["Event", "Calls", "Mean CPU ms", "Mean elapsed ms", "Total CPU s"], cal)}

The chronological study recorded {retail["training"]["accounts"]:,} distinct account histories before checking returns. A start creates the account ledger and solves the prior history. Repair and fresh each recompute one removal. Migrate and rebuild measure projection compilation. Serve measures a single issued decision. The outer jobs include reading and filtering the workbook. The [chronological receipt](retail.json) also gives summed logical bytes, object estimates, job and coordinator times.

Consult [resources.csv](resources.csv) for the full measurement grid, including intervention-specific controls, matched CPU differences, wall times, denominators and tail behavior. [phases.json](phases.json) and the [reproduction guide](../docs/run.md) describe the environment.
"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    folder = Path("evidence")
    report = generate(folder)
    path = folder / "costs.md"
    if a.write:
        path.write_text(report)
    elif report != path.read_text():
        raise ValueError("resource report differs from measured receipts")
    print("Verified", path)


if __name__ == "__main__":
    main()
