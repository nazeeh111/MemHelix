"""Make a fit-only tree and independently recompute the released decision audit."""

import argparse
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

from memhelix.media import checksum
from .population import UPSTREAM, SPEAKERS, episodes, teacher_map


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(path.suffix + ".part")
    temp.write_text(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def pinned(root, sha):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

    if git("rev-parse", "HEAD") != sha or git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError(f"require a clean checkout of {sha}")


def prepare(root, target):
    pinned(root, UPSTREAM)
    assert sum(map(len, SPEAKERS.values())) == len(set.union(*SPEAKERS.values()))
    files = [
        next(root.glob("benchmark/sft_data/*/train.jsonl")),
        root / "benchmark/train_memr1/loao_action_credit.py",
        root / "benchmark/train_memr1/hierarchical_credit.py",
        root / "benchmark/memengine/operation/memory_manager.py",
    ]
    for src in files:
        dest = target / src.relative_to(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    rows = {"train": [], "dev": []}
    # Split before any training process starts. Do not export final items to the fit tree.
    for line in episodes(root).read_text().splitlines():
        speaker = json.loads(line)["sample_id"]
        (fold,) = [k for k, names in SPEAKERS.items() if speaker in names]
        if fold in rows:
            rows[fold].append(line)
    episodes(target).parent.mkdir(parents=True, exist_ok=True)
    episodes(target).write_text("\n".join(rows["train"] + rows["dev"]) + "\n")
    assert len(teacher_map(target)) == 69
    sys.path.insert(0, str(target / "benchmark/memengine/operation"))
    import memory_manager as upstream

    counts = Counter()
    for line in files[0].read_text().splitlines():
        batch = upstream.parse_manager_batch(json.loads(line)["completion"])
        if not batch.valid or upstream.validate_manager_batch(batch, strict_schema=True):
            raise ValueError("invalid teacher transaction")
        counts.update(a.operation for a in batch.actions)
    # Exercise the real executor on the first, all-ADD transaction.
    first = json.loads(files[0].read_text().splitlines()[0])
    records, log = upstream.apply_manager_action(
        [], json.loads(rows["train"][0])["segment_turns"], first["completion"]
    )
    assert log["valid_action"] and len(records) == len(json.loads(first["completion"])["actions"])
    trail = root / "evolution/records/qwen35_9b"
    audit = []
    frontier = 2
    for f in sorted(trail.glob("*/formal_disposition.json")):
        r = json.loads(f.read_text())
        old, new = r["parent_primary_value"], r["candidate_primary_value"]
        decision = "RETAIN" if new is not None and new > old else "REJECT"
        assert r["parent_frontier_round"] == frontier and decision == r["decision"]
        if new is not None:
            assert r["metrics"]["count"] == 426 and abs(r["metrics"]["judge_mean"] - new) < 1e-10
        if decision == "RETAIN":
            frontier = r["round"]
        audit.append(
            {
                "round": r["round"],
                "previous": old,
                "score": new,
                "decision": decision,
                "parent": r["parent_frontier_round"],
                "sha256": checksum(f.read_bytes()),
            }
        )
    final = json.loads((trail / "frontier_state.json").read_text())
    assert frontier == final["current_round"] and len(audit) == 10
    result = {
        "upstream": UPSTREAM,
        "episodes_sha256": checksum(episodes(root).read_bytes()),
        "fit_tree": {
            str(p.relative_to(target)): checksum(p.read_bytes())
            for p in [episodes(target), *(target / f.relative_to(root) for f in files)]
        },
        "sessions": {k: len(v) for k, v in rows.items()},
        "teacher_actions": dict(counts),
        "validated_batches": 69,
        "executor_first_writes": len(records),
        "dispositions": audit,
        "published_frontier": final["formal_metrics"],
        "scope": "Retest dispositions 04-13 from released metrics, not raw judge calls. No earlier disposition files.",
    }
    save(target / "fit.json", result["fit_tree"])
    return result


def verify_tree(target):
    manifest = json.loads((target / "fit.json").read_text())
    if any(checksum((target / path).read_bytes()) != value for path, value in manifest.items()):
        raise ValueError("fit-only corpus or upstream implementation changed")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream", type=Path, default=Path(".local/upstream"))
    parser.add_argument("--fit", type=Path, default=Path(".local/fit"))
    parser.add_argument("--audit", default="results/upstream.json")
    args = parser.parse_args()
    result = prepare(args.upstream, args.fit)
    save(args.audit, result)
    print(result["teacher_actions"], result["published_frontier"], result["sessions"])
