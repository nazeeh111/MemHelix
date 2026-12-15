"""Measurements from the actual code paths. No inferred API cost or model inputs."""

import contextlib
import dataclasses
import json
import sys
import time


@contextlib.contextmanager
def meter(book, name):
    c, t = time.process_time_ns(), time.perf_counter_ns()
    try:
        yield
    finally:
        wall, cpu = time.perf_counter_ns() - t, time.process_time_ns() - c
        row = book.setdefault(name, [0, 0, 0])
        row[0] += cpu
        row[1] += wall
        row[2] += 1


def sizeof(obj, seen=None):
    """Approximate live Python object bytes, deduplicated by identity."""
    if seen is None:
        seen = set()
    if id(obj) in seen or isinstance(obj, type):
        return 0
    seen.add(id(obj))
    size = sys.getsizeof(obj)
    if isinstance(obj, dict):
        size += sum(sizeof(k, seen) + sizeof(v, seen) for k, v in obj.items())
    elif isinstance(obj, (tuple, list, frozenset, set)):
        size += sum(sizeof(x, seen) for x in obj)
    elif hasattr(obj, "__dict__"):
        size += sizeof(vars(obj), seen)
    elif dataclasses.is_dataclass(obj):
        size += sum(sizeof(getattr(obj, f.name), seen) for f in dataclasses.fields(obj))
    return size


def logical(values):
    return len(
        json.dumps(
            values, default=dataclasses.asdict, separators=(",", ":"), ensure_ascii=False
        ).encode()
    )


def storage(log):
    seen = set()
    raw = [list(log.index.sources.values()), list(log.lessons.values())]
    sizes = {
        "input_json": logical(raw),
        "list_json": logical([v.hits for v in log.observations.values()]),
    }
    for k, v in [
        ("sources", raw[0]),
        ("lessons", raw[1]),
        ("index", log.index),
        ("observations", log.observations),
        ("votes", log.table),
        ("reverse", log.reverse),
        ("dependencies", log.dependencies),
    ]:
        sizes[k] = sizeof(v, seen)
    sizes["query_reverse_alone"] = sizeof(
        {k: {u for u, _ in keys} for k, keys in log.reverse.items()}
    )
    sizes["list_reverse_alone"] = sizeof(log.reverse)
    return sizes
