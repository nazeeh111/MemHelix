"""Post-study contract test for the task-ID API. No score here enters the frozen study."""

from __future__ import annotations

import random
from collections import Counter

from memhelix import Manager, Memory
from memhelix.policy import MODEL_DIR
from memhelix.receipts import receipt
from .contract import clock, elapsed
from .prepare import save


def check(users=64):
    t = clock()
    checks = Counter()
    rng = random.Random(8052)
    starter = Manager.load(MODEL_DIR / "starter.json")
    target = Manager.load()
    for _ in range(users):
        with Memory(":memory:", manager=starter) as db:
            ids = []
            for tick in range(8):
                ref = rng.randrange(100000, 1000000)
                ids.append(db.put("task", f"Dispatch {ref} provisional choice = Blue"))
                # A plausible but unrelated result arrives before the intended one.
                db.put("document", f"Dispatch {ref} signed receipt = Silver")
                if tick == 3:
                    db.migrate(target)
                if tick < 2:
                    continue
                job = ids[tick - 2]
                pending = receipt(db, job)
                if pending["state"] != "pending" or pending["action"] is not None:
                    raise AssertionError("premature action")
                checks["before"] += 1
                outcome = f"Indigo-{tick}-{ref}"
                uid = db.put("outcome", "Dispatch receipt = " + outcome, parents=[job])
                answer = receipt(db, job)
                if answer["source"] != uid or answer["action"] != {
                    "operation": "select",
                    "value": outcome,
                }:
                    raise AssertionError("receipt mismatch")
                checks["after"] += 1
            for job in ids[-2:]:
                if receipt(db, job)["action"] is not None:
                    raise AssertionError("still pending")
                checks["pending"] += 1
            old = receipt(db, ids[0])["source"]
            new = db.correct(old, "Final dispatch = Amber")
            db.delete(receipt(db, ids[1])["source"])
            db.rollback(1)
            if receipt(db, ids[0])["source"] != new or receipt(db, ids[1])["state"] != "pending":
                raise AssertionError("withdrawal failed")
            checks["rollback"] += 1
    return {
        "scope": "post-study deterministic task-ID contract only",
        "users": users,
        "passed": dict(checks),
        "cost": elapsed(t),
    }


if __name__ == "__main__":
    result = check()
    print(result)
    save("results/receipt-check.json", result)
