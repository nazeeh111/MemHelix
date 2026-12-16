"""Dated customer baskets. Only the scoring process reads the second worksheet."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from memhelix.evolution.index import Evidence, Question

from .data import Trial, norm
from .seal import digest, sha

BOOK_SHA = "bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980"
FIRST = date(2009, 12, 1)
CUT = date(2010, 12, 1)
LATER = date(2011, 1, 1)
LAST = date(2011, 12, 10)
ROUNDS = 6
SOURCES = 48
QUERIES = 12
DAYS = 3
SKU = re.compile("[0-9]{5}[A-Z]{0,2}")


@dataclass(frozen=True)
class Prefix:
    sources: tuple[Evidence, ...]
    rounds: tuple[tuple[tuple[Trial, ...], tuple[Trial, ...]], ...]


def baskets(rows, start, stop, allowed=None):
    """One positive ordered quantity per account, day and product.

    The key of a duplicate line includes the invoice. A name tie is resolved
    without looking at quantity. Names and customer keys stay local.
    """
    data = defaultdict(lambda: defaultdict(dict))
    first = {}
    seen = set()
    for invoice, code, name, units, stamp, price, user, _ in rows:
        if not isinstance(stamp, datetime) or not start <= stamp.date() < stop:
            continue
        if not isinstance(user, int) or (allowed is not None and user not in allowed):
            continue
        sku = str(code).strip().upper()
        if (
            not str(invoice).isdigit()
            or not SKU.fullmatch(sku)
            or not isinstance(name, str)
            or not name.strip()
            or not isinstance(units, int)
            or units <= 0
            or not isinstance(price, (int, float))
            or price <= 0
        ):
            continue
        day = stamp.date().toordinal()
        key = user, day, str(invoice), sku, units
        title = norm(name)
        items = data[user][day]
        previous, total = items.get(sku, (title, 0))
        timekey = user, day, sku
        if (stamp, title) < (first.get(timekey, datetime.max), previous):
            first[timekey] = stamp
            previous = title
        items[sku] = previous, total + (units if key not in seen else 0)
        seen.add(key)
    return {u: dict(g) for u, g in data.items()}


def load(path, allowed=None):
    import openpyxl

    if sha(Path(path).read_bytes()) != BOOK_SHA:
        raise ValueError("unexpected workbook digest")
    book = openpyxl.load_workbook(path, data_only=True, read_only=True, keep_links=False)
    try:
        if book.sheetnames != ["Year 2009-2010", "Year 2010-2011"]:
            raise ValueError("unexpected workbook layout")
        held = allowed is not None
        rows = book.worksheets[int(held)].iter_rows(values_only=True, max_col=8)
        fields = [str(v).replace(" ", "").lower() for v in next(rows)]
        fields = [{"invoiceno": "invoice", "unitprice": "price"}.get(k, k) for k in fields]
        if fields != [
            "invoice",
            "stockcode",
            "description",
            "quantity",
            "invoicedate",
            "price",
            "customerid",
            "country",
        ]:
            raise ValueError("unexpected retail columns")
        return baskets(rows, LATER, LAST, allowed) if held else baskets(rows, FIRST, CUT)
    finally:
        book.close()


def cohort(data):
    # Membership and order depend on pre-cutoff days only.
    return sorted((u for u in data if len(data[u]) >= 6), key=lambda u: digest(["account", u]))


def sampled(day, items, cap):
    for sku in sorted(items, key=lambda k: (digest([day, k]), k))[:cap]:
        name, units = items[sku]
        yield f"sku{sku} {name}", str(units)


def requests(day, items, prefix):
    return tuple(
        Trial(Question(f"{prefix}-{i}", 2 * day, text), label)
        for i, (text, label) in enumerate(sampled(day, items, QUERIES))
    )


def prefix(days):
    dates = sorted(days)
    rounds = min(ROUNDS, len(dates) // 3)
    if rounds < 2 or any(not FIRST.toordinal() <= d < CUT.toordinal() for d in dates):
        raise ValueError("invalid pre-cutoff history")
    sources, batches = [], []
    for t in range(rounds):
        day, fit, gate = dates[3 * t : 3 * t + 3]
        for text, value in sampled(day, days[day], SOURCES):
            sources.append(Evidence(f"e{len(sources):04d}", 2 * day, text, value))
        batches.append((requests(fit, days[fit], f"f{t}"), requests(gate, days[gate], f"g{t}")))
    return Prefix(tuple(sources), tuple(batches))


def future(days):
    if any(not LATER.toordinal() <= d < LAST.toordinal() for d in days):
        raise ValueError("invalid later period")
    times = sorted(days)[:DAYS]
    return tuple(t for i, day in enumerate(times) for t in requests(day, days[day], f"x{i}"))
