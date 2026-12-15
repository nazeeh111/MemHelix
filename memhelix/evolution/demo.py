"""A live, generated print-shop example. No outside accounts or original files."""

import json

from ..fixtures import document, swatch


def batch(m, scope, color, *, received=True):
    request = m.add(
        "chat",
        json.dumps([{"role": "user", "content": "Draft color lilac"}]).encode(),
        value="lilac",
        media_type="application/json",
        scope=scope,
    )
    sample = m.add("image", swatch(color), media_type="image/png", scope=scope)
    receipt = None
    if received:
        receipt = m.add(
            "outcome",
            ("Accepted " + color).encode(),
            value=color,
            scope=scope,
            parents=[request, sample],
        )
    quote = m.add(
        "document", document("Quote red"), media_type="application/pdf", value="red", scope=scope
    )
    return request, sample, receipt, quote


def check(result, expected):
    if result["value"] != expected:
        raise RuntimeError(f"unexpected action {result}")
    return result


def demo(m):
    if m.inspect()["version"]:
        raise ValueError("run the demonstration in a new workspace")
    first = []
    for scope, color in [("one", "blue"), ("two", "pink")]:
        _, _, receipt, _ = batch(m, scope, color)
        x = m.issue("finish", scope=scope, split="fit")
        first.append((x["uid"], receipt))
        check(x["decision"], "lilac")
        # The external label is lineage-linked to its physical inspection.
        m.deliver(x["uid"], label=color, parents=[receipt])
    _, _, judge, _ = batch(m, "review", "green")
    q = m.issue("finish", scope="review", split="gate")["uid"]
    m.deliver(q, success=False)
    _, _, receipt, _ = batch(m, "today", "teal")
    yield "Before learning", check(m.answer("finish", scope="today"), "lilac")
    yield "Compile all policies consistent with the miss", m.seal()
    unsure = check(m.answer("finish", scope="today", explain=True), None)
    if unsure["audit"]["ask"] != q:
        raise RuntimeError("audit did not choose the unresolved gate")
    yield "Two possible histories", unsure
    untouched = m.add("chat", b"invoice paid", value="paid", scope="invoice")
    yield (
        "Agreement despite policy uncertainty",
        check(m.answer("invoice", scope="invoice"), "paid"),
    )
    m.adjudicate(q, "green", parents=[judge])
    yield "Adjudicated result", check(m.answer("finish", scope="today"), "teal")
    request, image, _, quote = batch(m, "tomorrow", "purple", received=False)
    yield "Waiting for a delayed receipt", check(m.answer("finish", scope="tomorrow"), "")
    arrived = m.add(
        "outcome", b"Accepted purple", value="purple", scope="tomorrow", parents=[request, image]
    )
    yield "Receipt arrived", check(m.answer("finish", scope="tomorrow"), "purple")
    corrected = m.correct(
        arrived, "outcome", b"Revised orange", value="orange", scope="tomorrow", parents=[request]
    )
    yield "Corrected receipt", check(m.answer("finish", scope="tomorrow"), "orange")
    retired = m.withdraw(image, quote)
    yield "Withdraw the image and quote", retired
    m.rebuild()
    m.rollback(0)
    check(m.answer("finish", scope="tomorrow"), "orange")
    m.rollback(1)
    yield (
        "After rebuilding and rolling back",
        check(m.answer("finish", scope="tomorrow"), "orange"),
    )
    # Remove one of the two lessons. The other alone cannot pay the switching cost.
    m.withdraw(first[0][1])
    yield "Withdraw a training receipt", check(m.answer("finish", scope="today"), "lilac")
    if not m.validate() or set([image, quote, arrived, first[0][1]]) & set(m.inspect()["inputs"]):
        raise RuntimeError("invalid source closure")
    if m.original(corrected) != b"Revised orange" or not m.original(untouched):
        raise RuntimeError("unrelated original was lost")
    if m.original(receipt) != b"Accepted teal":
        raise RuntimeError("live receipt disappeared when a different source was withdrawn")
    yield (
        "Verified against a fresh reconstruction",
        dict(valid=True, retired=m.inspect()["retired"]),
    )
