"""Read-only scoring, with exact-plan reuse and explicit observation-time probes."""

from collections import Counter, defaultdict
from math import log
from time import perf_counter_ns

from memhelix.policy import digest, terms
from memhelix.reader import LIMIT, get_reader, query_terms, rank

from .metrics import add_rates, evaluate_probe
from .population import Probe

READERS = ("linear", "quadratic")


def ranked_bank(cards, manager, now):
    """Prepare the BM25 corpus once. Keep the same document length, ties and k as the service."""
    if manager.rule != "bm25":
        return lambda question: rank(question, cards, manager.recipe, now, manager.rule)
    docs = [terms(c.source.title + " " + c.source.text) for c in cards]
    counts = [Counter(doc) for doc in docs]
    df = Counter(w for doc in counts for w in doc)
    avg = sum(map(len, docs)) / len(docs) or 1
    weights = {w: log(1 + (len(docs) - n + 0.5) / (n + 0.5)) for w, n in df.items()}

    def score(question):
        q = query_terms(question, manager.recipe)
        scores = [
            sum(
                weights[w] * freq[w] * 2.2 / (freq[w] + 1.2 * (0.25 + 0.75 * len(d) / avg))
                for w in q & freq.keys()
            )
            for d, freq in zip(docs, counts)
        ]
        order = sorted(
            range(len(cards)), key=lambda i: (scores[i], cards[i].source.at, i), reverse=True
        )
        return [(cards[i], scores[i]) for i in order[:LIMIT] if scores[i] > 0]

    return score


def final_read(manager, h, bank):
    now = bank[-1].source.at + 1
    start = perf_counter_ns()
    retriever = ranked_bank(bank, manager, now)
    hits = [retriever(q.question) for q in h.later]
    ranking = perf_counter_ns() - start
    base = {
        "keys": sum(len(c.keys) for c in bank),
        "cards": len(bank),
        "index_bytes": sum(
            len(w.encode()) + len(c.source.id.encode()) for c in bank for w in c.keys
        ),
        "source_bytes": sum(len(c.source.text.encode()) for c in bank),
        "evidence_words": sum(len(c.source.text.split()) for c in bank),
    }
    base.update(Counter("plan_" + c.plan for c in bank))
    base["served_words"] = sum(len(c.source.text.split()) for cards in hits for c, _ in cards)
    out = {}
    for name in READERS:
        read_start = perf_counter_ns()
        reader = get_reader(name)
        total, by_group = Counter(), defaultdict(Counter)
        for q, top in zip(h.later, hits, strict=True):
            answer = reader.answer(q.question, top, now, action=q.action)
            record = evaluate_probe(q, answer)
            total.update(record)
            by_group[q.group].update(record)
        out[name] = {
            **base,
            **add_rates(total),
            "by_group": dict(by_group),
            "read_ns": perf_counter_ns() - read_start,
        }
    return out, ranking


def delivery(manager, h, bank):
    """For each of six receipts execute the identical action request at t-1 and t."""
    counters = {name: defaultdict(Counter) for name in READERS}
    cases = []
    for i, session in enumerate(h.sessions):
        if i >= 2:
            (p,) = [q for q in session.probes if q.group == "delayed"]
            cases.append(("before", i, Probe(p.question, None, (), "pending", True)))
            cases.append(("after", i + 1, p))
        if i >= len(h.sessions) - 2:
            (p,) = [q for q in session.probes if q.group == "pending"]
            cases.append(("still_pending", len(h.sessions), p))
    for phase, at, q in cases:
        available = [c for c in bank if c.source.at <= at]
        hits = rank(q.question, available, manager.recipe, at, manager.rule)
        for reader in READERS:
            answer = get_reader(reader).answer(q.question, hits, at, action=True)
            counters[reader][phase].update(evaluate_probe(q, answer))
    return {
        name: {phase: dict(counter) for phase, counter in values.items()}
        for name, values in counters.items()
    }


def read_comparison(h, models_by_seed, temporal):
    # Isolate the writer from the labels. Index length and order belong to the cache key.
    from .metrics import build

    cache, rows = {}, []
    for seed, models in models_by_seed.items():
        for arm, m in models.items():
            start = perf_counter_ns()
            cards = build(m, h)
            write_ns = perf_counter_ns() - start
            key = digest([m.rule, vars(m.recipe), [c.plan for c in cards]])
            reused = key in cache
            if not reused:
                out, ranking_ns = final_read(m, h, cards)
                start = perf_counter_ns()
                timed = delivery(m, h, cards) if temporal else {}
                pair_ns = perf_counter_ns() - start if temporal else 0
                cache[key] = out, ranking_ns, timed, pair_ns
            out, ranking_ns, timed, pair_ns = cache[key]
            for name in READERS:
                record = dict(out[name])
                cost = {
                    "reused": reused,
                    "write_ns": write_ns if name == READERS[0] else 0,
                    "rank_ns": ranking_ns if not reused and name == READERS[0] else 0,
                    "read_ns": 0 if reused else record["read_ns"],
                    "delivery_ns": pair_ns if not reused and name == READERS[0] else 0,
                }
                record.pop("read_ns")
                if temporal:
                    record["delivery"] = timed[name]
                rows.append({"seed": seed, "arm": arm, "reader": name, "cost": cost, **record})
    return rows, len(cache) * len(READERS)
