"""Compile the union of currently reachable programs for serving."""

from __future__ import annotations

from dataclasses import dataclass

from .index import Index, features


def programs(reach, scoped):
    anchors = {4} if scoped else {0, 1}
    states = range(4, 8) if scoped else range(4)
    return tuple(sorted(anchors | {p[s] for p in reach.final for s in states}))


def required(active):
    arms = set(active)
    return (bool(arms & {0, 2, 3}), bool(arms & {1, 3}), 2 in arms)


@dataclass(frozen=True)
class Migration:
    compiled: int
    reused: int
    removed: int
    fields: int
    unscoped: tuple[int, ...]
    scoped: tuple[int, ...]


class Serving:
    """A compact projection. An unused feature is absent from this index.

    Evidence IDs must be immutable. Full training witnesses live separately.
    For a true rebuild, supply no previous index.
    """

    def __init__(self, log, reach, previous=None):
        self.reader = log.reader
        self.reach = reach
        self.arms = (programs(reach, False), programs(reach, True))
        masks = tuple(map(required, self.arms))
        old = previous.index if previous is not None else Index()
        compiled = reused = fields = 0
        self.index = Index()
        for uid, item in log.index.sources.items():
            group = bool(item.scope)
            mask = masks[group]
            fields += sum(mask)
            if item == old.sources.get(uid) and mask == required(previous.arms[group]):
                data = old.data[uid]
                reused += 1
            else:
                data = features(item.text) if any(mask) else (None,) * 3
                data = tuple(v if active else None for active, v in zip(mask, data))
                compiled += 1
            self.index.sources[uid] = item
            self.index.data[uid] = data
            self.index.scopes[item.scope][uid] = item
        self.migration = Migration(
            compiled,
            reused,
            len(old.sources.keys() - self.index.sources.keys()),
            fields,
            *self.arms,
        )

    def observe(self, q):
        return self.index.observe(q, self.reader, self.arms[bool(q.scope)])

    def certify(self, q):
        obs = self.observe(q)
        options = {}
        for p in self.reach.final:
            value, cite = obs.read(p)
            option = options.setdefault(value, {"value": value, "sources": set(), "policies": 0})
            if cite is not None:
                option["sources"].update(
                    obs.hits[p[obs.state]] if self.reader == "plurality" else (cite,)
                )
            option["policies"] += 1
        for option in options.values():
            option["sources"] = sorted(option["sources"])
        actions = sorted(options)
        value = actions[0] if len(actions) == 1 else None
        status = "ambiguous" if value is None else ("certified" if value else "decline")
        return dict(
            status=status, value=value, state=obs.state, options=[options[k] for k in actions]
        )
