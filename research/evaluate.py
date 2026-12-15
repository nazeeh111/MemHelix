"""Score frozen models. No training code, optimizer or promotion call lives on this path."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from memhelix.media import checksum
from memhelix.policy import digest

from .contract import SEEDS, clock, elapsed
from .freeze import COUNT, model_map, packed, unpack, verify
from .heldout import read_comparison
from .migration import MODES, paired_store
from .online import prequential, stream
from .population import LOCOMO, UPSTREAM, episodes, gallery, generated, locomo
from .prepare import pinned, save

PARTS = ("service", "shift", "gallery", "locomo", "online", "migration")


def verify_blob(path, expected):
    body = Path(path).read_bytes()
    actual = hashlib.sha1(f"blob {len(body)}\x00".encode() + body).hexdigest()
    if actual != expected:
        raise ValueError("input blob mismatch")


def public_histories(part, spec):
    if part == "gallery":
        upstream = Path(".local/upstream")
        pinned(upstream, UPSTREAM)
        if (
            checksum(episodes(upstream).read_bytes())
            != json.loads(Path("results/upstream.json").read_text())["episodes_sha256"]
        ):
            raise ValueError("upstream episodes changed")
        hs = gallery(upstream, "test")
    elif part == "locomo":
        source = Path(".local/locomo")
        pinned(source, LOCOMO)
        verify_blob(source / "data/locomo10.json", spec["locomo_blob"])
        hs = locomo(source)
    else:
        return None
    if len(hs) != COUNT[part]:
        raise ValueError("unexpected public split")
    return hs


def cases(part, index, histories, models, namespace):
    if part == "online":
        rows = []
        for seed, selection in models.items():
            for adaptive in (False, True):
                result, _ = prequential(selection["recursive"], stream(namespace, index), adaptive)
                rows.append(
                    {
                        "seed": seed,
                        "arm": "online" if adaptive else "frozen",
                        "switching": bool(index % 2),
                        **result,
                    }
                )
        return rows, len(rows)
    if part == "migration":
        h = generated(namespace + "-switch", index)
        rows = []
        for seed, selection in models.items():
            for missing in (False, True):
                for mode in MODES:
                    item = paired_store(
                        h,
                        index,
                        selection["E0"],
                        selection["recursive"],
                        mode,
                        missing,
                        folder=Path("runs"),
                    )
                    rows.append({"seed": seed, "arm": mode, **item})
        return rows, len(rows)
    h = (
        histories[index]
        if histories
        else generated(namespace + "-" + part, index, part == "shift")
    )
    return read_comparison(h, models, not histories)


def validate_checkpoint(path, seal, part, i):
    record = unpack(path)
    supplied = record.pop("checksum")
    if digest(record) != supplied or (record["seal"], record["part"], record["i"]) != (
        seal,
        part,
        i,
    ):
        raise ValueError(f"invalid evaluation receipt {path}")
    return record


def score(part, shard=0, shards=1):
    start = clock()
    frozen, models = verify()
    track = "gallery" if part in {"gallery", "locomo"} else "service"
    choices = {seed: model_map(frozen, models, track, seed) for seed in SEEDS}
    namespace = frozen["spec"]["namespace"]
    seal = frozen["digest"]
    folder = Path("runs/scored") / seal / part
    folder.mkdir(exist_ok=True, parents=True)
    histories = public_histories(part, frozen["spec"])
    setup_cost = elapsed(start)
    if not 0 <= shard < shards:
        raise ValueError("invalid shard")
    for i in range(shard, COUNT[part], shards):
        path = folder / f"{i:04}.json.gz"
        if path.exists():
            validate_checkpoint(path, seal, part, i)
            continue
        t = clock()
        rows, n = cases(part, i, histories, choices, namespace)
        record = {
            "part": part,
            "i": i,
            "seal": seal,
            "rows": rows,
            "executions": n,
            "cost": elapsed(t),
            "setup": setup_cost if i == shard else None,
        }
        temp = path.with_suffix(".tmp")
        temp.write_bytes(packed({**record, "checksum": digest(record)}))
        temp.replace(path)
        print(part, i, "saved", len(rows), "rows", round(record["cost"]["wall_s"], 3), flush=True)
    print(part, shard, "complete", elapsed(start), flush=True)


def collect():
    frozen, _ = verify()
    seal = frozen["digest"]
    outputs = {}
    for part in PARTS:
        folder = Path("runs/scored") / seal / part
        receipts = [
            validate_checkpoint(folder / f"{i:04}.json.gz", seal, part, i)
            for i in range(COUNT[part])
        ]
        keys = None
        for record in receipts:
            identities = [
                (r["seed"], r["arm"], r.get("reader"), r.get("missing")) for r in record["rows"]
            ]
            if len(set(identities)) != len(identities) or (keys and identities != keys):
                raise ValueError("incomplete paired comparison")
            keys = identities
        path = Path("results") / (part + ".json.gz")
        path.write_bytes(packed(receipts))
        outputs[part] = {
            "sha256": checksum(path.read_bytes()),
            "histories": len(receipts),
            "rows": sum(len(r["rows"]) for r in receipts),
            "executions": sum(r["executions"] for r in receipts),
        }
    save("results/receipts.json", {"freeze": seal, "parts": outputs})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("parts", choices=(*PARTS, "all", "collect"), nargs="+")
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    args = p.parse_args()
    for part in args.parts:
        if part == "collect":
            collect()
        elif part == "all":
            for name in PARTS:
                score(name)
            collect()
        else:
            score(part, args.shard, args.shards)
