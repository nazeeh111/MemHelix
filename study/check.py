"""Check the complete public receipts and internal paired comparisons without any corpus."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from memhelix.evolution.index import STATES, A
from memhelix.evolution.weights import supervised

from . import seal, structure
from .adapt import BUDGET, METHODS, TARGETED
from .choice import SAMPLE
from .data import BLOCK, EPOCHS, LEARN, PENDING, TEST, N
from .evaluate import BUDGETS, METRICS, READERS
from .streams import SCENARIOS, as_digits

ROOT = Path("evidence")
SAFE = re.compile(r"(?:clinc|bank|sgd|studio|[0-8]{8}|e\d+|d\d+-\d+|qd?\d+)$")
EXPECTED = {f"{k}_{b}" for k in METHODS for b in BUDGETS} | {
    "consistent",
    "quarter",
    "unique_policy",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def numeric(x):
    if isinstance(x, str):
        require(SAFE.fullmatch(x), "unexpected string in a numeric record")
    elif isinstance(x, dict):
        for k, v in x.items():
            require(re.fullmatch(r"[a-zA-Z0-9_]+", k), "unexpected record field")
            numeric(v)
    elif isinstance(x, (tuple, list)):
        for v in x:
            numeric(v)
    else:
        require(x is None or isinstance(x, (int, float, bool)), "non-numeric archive payload")


def policy(p):
    return len(p) == STATES and all("0" <= v < str(A) for v in p)


def valid_policies(values):
    return bool(values) and values == sorted(set(values)) and all(policy(k) for k in values)


def check_adaptation(a):
    start = as_digits(supervised().initial)
    totals = dict(
        histories=sum(N.values()),
        runs=len(a["records"]),
        interventions=0,
        paired_replays=0,
        delayed_rows=0,
        asked=0,
        policy_sets_checked=0,
        opposed_witness_pairs=0,
        unknowns=0,
    )
    for r in a["records"]:
        numeric(r)
        cases = r["scenarios"]
        require(set(cases) == set(SCENARIOS), "incomplete intervention grid")
        totals["delayed_rows"] += LEARN
        n = (r["source_count"] + 9) // 10
        for case, v in cases.items():
            totals["interventions"] += 1
            removed = len(v["removed"])
            require(
                removed == len(set(v["removed"]))
                and (removed == n or (case == "uncited" and removed < n)),
                "withdrawal size",
            )
            work = v["work"]
            require(set(work) == {"fresh", "suffix", "lists", "query"}, "repair methods")
            base = work["fresh"]
            require(
                all(
                    x["removed"] == removed and x["direct_lessons"] == base["direct_lessons"]
                    for x in work.values()
                ),
                "inconsistent source closure",
            )
            require(
                base["refreshed_rows"] + base["direct_lessons"] == LEARN, "incomplete fresh log"
            )
            require(
                work["query"]["refreshed_rows"] == work["lists"]["refreshed_rows"]
                and work["lists"]["lists"]
                <= work["query"]["lists"]
                <= work["suffix"]["lists"]
                <= base["lists"],
                "invalid list work",
            )
            for method, data in work.items():
                require(v["clock"][method][2] == 1, "unmeasured replay")
                if method != "lists":
                    require(
                        data["lists"] == A * data["refreshed_rows"],
                        "expected complete query lists",
                    )
            totals["paired_replays"] += len(work) - 1
            require(
                len(v["gate_n"]) == EPOCHS
                and sum(v["gate_n"]) + base["direct_lessons"] == BLOCK * EPOCHS,
                "wrong surviving judgment count",
            )
            require(
                0 <= v["revealed"] <= v["unknown"] <= sum(v["gate_n"]), "incorrect label count"
            )
            totals["unknowns"] += v["unknown"]
            full = v["policy"]["fresh"]
            require(
                v["policy"]["supervised"] == start and all(map(policy, v["policy"].values())),
                "invalid deployed program",
            )
            require(
                len(v["truth_path"]) == EPOCHS + 1
                and v["truth_path"][0] == start
                and v["truth_path"][-1] == full
                and all(map(policy, v["truth_path"])),
                "full feedback path",
            )
            require(
                sum(a != b for a, b in zip(v["truth_path"], v["truth_path"][1:])) == v["promoted"],
                "promotion count",
            )
            require(
                all(valid_policies(v[k]) for k in ("possible", "quarter", "before"))
                and full in v["quarter"]
                and set(v["quarter"]) <= set(v["possible"])
                and v["policy"]["retain"] in v["before"],
                "incompatible controller set",
            )
            d = v["dependence"]
            require(
                0
                <= d["pivotal"]
                <= d["fixed"]
                <= d["comparisons"]
                <= d["all_disagree"]
                <= v["unknown"],
                "invalid dependence set",
            )
            require((d["fixed"] == 0) == (len(v["possible"]) == 1), "unresolved constant")
            for k, stale in v["shortcut"].items():
                require(
                    valid_policies(stale["possible"])
                    and stale["excludes"] == (full not in stale["possible"])
                    and stale["wrong_set"] == (v["possible"] != stale["possible"])
                    and (stale["wrong_path"] or v["policy"][k] == full),
                    "shortcut mismatch",
                )
            require(set(v["trajectory"]) == set(METHODS), "acquisition methods")
            for method, steps in v["trajectory"].items():
                require(
                    1 <= len(steps) <= BUDGET + 1 and steps[0]["p"] == v["possible"], "wrong start"
                )
                require(len(steps) == BUDGET + 1 or steps[-1]["p"] == [full], "early stop")
                asked = set()
                last = set(v["possible"])
                for i, step in enumerate(steps):
                    require(
                        valid_policies(step["p"]) and full in step["p"] and set(step["p"]) <= last,
                        "eliminated the reference",
                    )
                    totals["policy_sets_checked"] += 1
                    last = set(step["p"])
                    if i < len(steps) - 1:
                        require(
                            step["ask"] not in asked and len(last) > 1,
                            "repeated label or resolved",
                        )
                        asked.add(step["ask"])
                    else:
                        require("ask" not in step, "terminal acquisition")
                totals["asked"] += len(asked)
            pending = v["pending"]
            require(0 <= pending["ambiguous"] <= PENDING, "pending count")
            if pending["ambiguous"]:
                totals["opposed_witness_pairs"] += 1
                init = pending["initial"]
                require(
                    1 <= init["lower"] <= init["worst"] <= pending["fixed"]
                    and init["relevant"] == pending["fixed"]
                    and len(pending["minimax"]) <= init["worst"],
                    "invalid question budget",
                )
                for method in TARGETED:
                    ids = pending[method]
                    require(1 <= len(ids) == len(set(ids)) <= v["unknown"], "targeted audit log")
    return totals


def check_questions(s, training):
    structure.pair(s, training)
    n = disputed = exact = 0
    for row in s["records"]:
        numeric(row)
        for case in row["scenarios"].values():
            n += PENDING
            disputed += len(case["requests"])
            for item in [case["controller"], *case["requests"]]:
                require(
                    0 <= item["degree"] <= item["lower"] <= item["upper"] <= item["fixed"]
                    and item["exact"] == (item["lower"] == item["upper"])
                    and (not item["read_once"] or item["exact"]),
                    "invalid structural proof",
                )
            exact += sum(q["exact"] for q in case["requests"])
    return dict(requests=n, disputed=disputed, exact_costs=exact)


def check_values(values, n):
    out = {}
    for name, row in values.items():
        require(len(row) == len(METRICS) and all(isinstance(k, int) for k in row), "metric schema")
        m = dict(zip(METRICS, row))
        require(
            m["n"] == n == m["definite"] + m["ambiguous"] == m["nonempty"] + m["empty_target"]
            and m["definite"] == m["emitted"] + m["declined"],
            "inconsistent denominators",
        )
        require(
            m["emitted"] == m["useful"] + m["wrong_value"]
            and m["useful"] <= m["correct"] <= m["definite"]
            and not m["no_source"],
            "invalid recall or unsupported output",
        )
        require(
            m["fresh_gain"] == m["fresh_correct"] - m["correct"]
            and m["kept"] <= m["kept_base"] <= m["available"] <= m["nonempty"]
            and m["available_correct"] <= m["available"],
            "inconsistent retention",
        )
        if name in EXPECTED:
            require(m["wrong_replay"] == 0, "false certification")
        out[name] = m
    require(
        all(x["fresh_correct"] == out["fresh"]["correct"] for x in out.values()), "reference drift"
    )
    return out


def check_scoring(b, a):
    queries = identified = 0
    for r, old in zip(b["records"], a["records"], strict=True):
        numeric(r)
        require(seal.key(r) == seal.key(old) and set(r["scenarios"]) == set(SCENARIOS), "pairing")
        for case, data in r["scenarios"].items():
            require(
                set(data["scores"]) == set(READERS) and len(data["clock"]["latency"]) == TEST,
                "incomplete reader grid",
            )
            policies = old["scenarios"][case]
            for raw in data["scores"].values():
                require(
                    EXPECTED <= raw.keys() and policies["policy"].keys() <= raw.keys(),
                    "missing arm",
                )
                m = check_values(raw, TEST)
                for method in METHODS:
                    last = m["consistent"]
                    for budget in BUDGETS:
                        step = m[f"{method}_{budget}"]
                        require(
                            step["definite"] >= last["definite"]
                            and step["correct"] >= last["correct"],
                            "refinement lost a certified answer",
                        )
                        last = step
                require(
                    m["consistent"]["definite"] <= m["quarter"]["definite"]
                    and m["unique_policy"]["definite"]
                    == TEST * int(len(policies["possible"]) == 1),
                    "identification error",
                )
                for k, p in policies["policy"].items():
                    if p == policies["policy"]["fresh"]:
                        require(raw[k] == raw["fresh"], "same policy changed action")
                queries += TEST
                identified += m["consistent"]["definite"]
    return dict(reader_queries=queries, identified=identified, disagreements=0)


def check_reader(c):
    calls = questions = 0
    for r in c["records"]:
        numeric(r)
        rows = r["records"]
        require(
            len(rows) in (SAMPLE, SAMPLE + 1)
            and [x["ordinal"] for x in rows if not x["extra"]] == list(range(SAMPLE)),
            "transfer set",
        )
        for x in rows:
            if x["extra"]:
                require(SAMPLE <= x["ordinal"] < TEST and x["lists"] > 1, "invalid enriched case")
            m = check_values(x["scores"], 1)
            require(
                all(m[k]["wrong_replay"] == 0 for k in ("consistent", "terminal_4", "uniform_4")),
                "reader certificate",
            )
            for count, pick, tokens, wall, cpu in x["calls"]:
                require(
                    2 <= count <= 4
                    and 0 <= pick < count
                    and 0 < tokens <= 768
                    and min(cpu, wall) >= 0,
                    "invalid inference",
                )
                calls += 1
            questions += 1
    return dict(queries=questions, calls=calls, disagreements=0)


def load(folder, phase, freeze, parent):
    path = Path(folder) / (phase + ".json.gz")
    data = seal.unpack(path)
    if phase == "structure":
        result = structure.validate(data)
    else:
        result = seal.validate(data, phase, freeze, parent)
    return data, dict(logical=result, file=seal.sha(path.read_bytes()), bytes=path.stat().st_size)


def check(folder=ROOT, *, training=False, write=False):
    freeze = seal.verify()
    files = {}
    a, files["adapt"] = load(folder, "adapt", freeze, None)
    counts = check_adaptation(a)
    s, files["structure"] = load(folder, "structure", freeze, None)
    extra = check_questions(s, a)
    main = dict(freeze=freeze, artifacts=files.copy(), counts=counts, structural=extra)
    publish(main, Path(folder) / "training.json", write)
    if training:
        return main
    b, files["score"] = load(folder, "score", freeze, a["result"])
    scoring = check_scoring(b, a)
    c, files["reader"] = load(folder, "reader", freeze, a["result"])
    transfer = check_reader(c)
    data = dict(**{**main, "artifacts": files}, scoring=scoring, transfer=transfer)
    publish(data, Path(folder) / "verification.json", write)
    return data


def publish(data, path, write):
    if write:
        path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    elif data != json.loads(path.read_bytes()):
        raise ValueError(f"unexpected data in {path}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, default=ROOT)
    p.add_argument("--write", action="store_true", help="generate a receipt after validation")
    p.add_argument("--training", action="store_true", help="verify pre-evaluation receipts only")
    opt = p.parse_args()
    print(json.dumps(check(opt.folder, training=opt.training, write=opt.write), indent=2))
