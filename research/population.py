"""Benchmark adapters. Gold probes live outside Source and are never passed to Manager."""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from memhelix.fixtures import document, swatch
from memhelix.media import PALETTE, decode
from memhelix.policy import Source

UPSTREAM = "c294fbe0f6236469a53ce9d9f27b3901942e189d"
LOCOMO = "3eb6f2c585f5e1699204e3c3bdf7adc5c28cb376"
SPEAKERS = {
    "train": {"Leo", "Lena", "Julian", "Julian Vance", "Maya", "Evelyn", "Marcus"},
    "dev": {"Lin", "Alex Chen"},
    "test": {"Maria", "Sophie", "Ethan", "Aiden"},
}
LOCO_TEST = {"conv-26", "conv-30", "conv-41", "conv-43", "conv-48", "conv-49"}


@dataclass(frozen=True, slots=True)
class Probe:
    question: str
    gold: str | None
    support: tuple[str, ...]
    group: str
    action: bool = False


@dataclass(frozen=True)
class Session:
    sources: tuple[Source, ...]
    probes: tuple[Probe, ...]


@dataclass(frozen=True)
class History:
    user: str
    sessions: tuple[Session, ...]
    later: tuple[Probe, ...]


def episodes(root):
    return Path(root) / "benchmark/episodes/episodes_train15_grpo_session.jsonl"


def gallery(root, split):
    """Filter by speaker before building any observations or rewards."""
    histories = defaultdict(list)
    available = defaultdict(dict)
    for line in episodes(root).read_text().splitlines():
        row = json.loads(line)
        if row["sample_id"] not in SPEAKERS[split]:
            continue
        name = row["data_name"]
        at = row["episode_index"] + 1
        assert at == len(histories[name]) + 1
        sources = []
        for turn in row["segment_turns"]:
            images = turn.get("images", [])
            captions = "\n".join(im["caption"] for im in images if im.get("caption"))
            s = Source(
                turn["dialogue_id"],
                "image" if images else "chat",
                (turn["text"] + "\n" + captions).strip(),
                at,
                title=turn.get("timestamp") or "",
                image_id=images[0]["img_id"] if images else "",
            )
            sources.append(s)
            available[name][s.id] = s.id
            available[name].update({im["img_id"]: s.id for im in images})
        probes = []
        for qa in row["qa_group"]:
            if (
                qa["completion_turn"] > row["end_turn"]
                or not set(qa["clue"]) <= available[name].keys()
            ):
                raise ValueError("future clue in reward")
            probes.append(
                Probe(
                    qa["question"],
                    str(qa["gold_answer"]),
                    tuple(available[name][uid] for uid in qa["clue"]),
                    qa["category"],
                )
            )
        histories[name].append(Session(tuple(sources), tuple(probes)))
    return [
        History(name, tuple(series), tuple(q for s in series for q in s.probes))
        for name, series in histories.items()
    ]


def locomo(path):
    out = []
    for sample in json.loads((Path(path) / "data/locomo10.json").read_text()):
        if sample["sample_id"] not in LOCO_TEST:
            continue
        c = sample["conversation"]
        sessions = []
        for i in sorted(int(k[8:]) for k in c if re.fullmatch("session_[0-9]+", k)):
            turns = []
            for turn in c[f"session_{i}"]:
                cap = turn.get("blip_caption") or ""
                text = f"{turn['speaker']}: {turn.get('text', '')} {cap}".strip()
                turns.append(
                    Source(
                        turn["dia_id"],
                        "image" if cap else "chat",
                        text,
                        i,
                        title=c.get(f"session_{i}_date_time", ""),
                    )
                )
            sessions.append(Session(tuple(turns), ()))
        probes = []
        for q in sample["qa"]:
            negative = int(q["category"]) == 5
            probes.append(
                Probe(
                    q["question"],
                    None if negative else str(q["answer"]),
                    () if negative else tuple(q.get("evidence", [])),
                    str(q["category"]),
                )
            )
        out.append(History(sample["sample_id"], tuple(sessions), tuple(probes)))
    if {h.user for h in out} != LOCO_TEST or sum(len(h.later) for h in out) != 1174:
        raise ValueError("unexpected LoCoMo evaluation split")
    return out


def seed_for(key):
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "little")


BASE = ("Alder", "Birch", "Fern", "Juniper", "Linden", "Elm", "Pine", "Maple", "Aspen", "Oak")
SHIFT = (
    "Vela",
    "Lyra",
    "Aquila",
    "Lupus",
    "Carina",
    "Dorado",
    "Fornax",
    "Pictor",
    "Pyxis",
    "Tucana",
)
LEADS = ("Rina", "Tariq", "Omar", "Ada", "Elia", "Pia", "Ren", "Amal", "Maya", "Inez")
FILL = (
    "For the next gathering we agreed to keep the",
    "After reviewing three offers the team chose the",
    "Please save this in case anyone needs it again, the",
    "For the new booking, the",
    "Today's note says the",
    "The",
    "",
)
DOMAINS = (
    (
        ("courier", "ship", "dispatch"),
        ("folder", "binder", "archive"),
        ("gate", "platform", "terminal"),
        ("owner", "lead", "contact"),
    ),
    (
        ("venue", "hall", "site"),
        ("badge", "permit", "pass"),
        ("deadline", "cutoff", "due"),
        ("owner", "coordinator", "manager"),
    ),
)


def generated(namespace, index, shifted=False):
    """Eight sessions. Outcome receipts for session t arrive two sessions later."""
    user = f"{namespace}-{index:04}"
    rng = random.Random(seed_for(user))
    projects = rng.sample(SHIFT if shifted else BASE, 5)
    fields = DOMAINS[int(shifted)]
    dates = rng.sample(range(100, 999), 40)
    series, later = [], []
    jobs = {}
    for t in range(8):
        sources, probes = [], []
        for j in range(4):
            project = projects[(t + j) % 4]
            kind = ("chat", "document", "task", "image")[j]
            uid = f"{t}.{j}"
            field, alias, alias2 = fields[(t // 4 * 2 + j) % 4]
            title = ""
            code = f"{rng.choice(LEADS)}-{dates[4 * t + j]}"
            if j == 3:
                code = rng.choice(tuple(PALETTE)[:8])
                title = f"{project} {'winter' if t < 4 else 'summer'}"
                text, _ = decode("image", swatch(code, index * 10 + t), "image/png", title)
                q = f"What {rng.choice(['color', 'shade', 'hue'])} is the {title} photo?"
                group = "pixels"
            else:
                season = "winter" if t < 4 else "summer"
                context = f"{project} {season}"
                order = rng.randrange(3)
                base = rng.choice((f"{field} for {context}", f"{context} {field}"))
                text = f"{rng.choice(FILL)} {base} = {code}".strip()
                attr = (field, alias, alias2)[order]
                q = rng.choice(
                    (
                        f"What is the {attr} for {context}?",
                        f"Please select {context} {attr}",
                        f"{context} {attr}?",
                    )
                )
                group = kind
                if kind == "task":
                    jobs[t] = (context, uid)
                    text = f"Task {text}"
                    q = f"Which {attr} for the {context} task?"
                if kind == "document":
                    text, _ = decode("document", document(text), "application/pdf")
                    q = q.rstrip("?") + " in the memo?"
            sources.append(Source(uid, kind, text, t + 1, title))
            p = Probe(q, code, (uid,), group, action=(j == 2 or (shifted and j == 1)))
            probes.append(p)
            later.append(p)
        if t >= 2:
            context, job_id = jobs[t - 2]
            uid = f"{t}.receipt"
            value = f"{rng.choice(('North', 'South', 'East', 'West'))}-{dates[32 + t]}"
            text = f"Confirmation received for {context} task outcome = {value}"
            sources.append(Source(uid, "outcome", text, t + 1))
            p = Probe(
                f"Select the confirmed {context} task result", value, (uid,), "delayed", True
            )
            probes.append(p)
            later.append(p)
        probes.append(
            Probe(f"Which outcome is confirmed for {jobs[t][0]}?", None, (), "pending", True)
        )
        later.append(
            Probe(
                f"Which {fields[t % 4][0]} for {projects[4]} in week {t + 1}?",
                None,
                (),
                "absent",
                t % 2 == 1,
            )
        )
        series.append(Session(tuple(sources), tuple(probes)))
    return History(user, tuple(series), tuple(later))


def population(namespace, n, shifted=False):
    return [generated(namespace, i, shifted) for i in range(n)]


def teacher_map(root):
    """Project each released teacher transaction to one index action per source turn."""
    train = next((Path(root) / "benchmark/sft_data").glob("*/train.jsonl"))
    mapped = {}
    for line in train.read_text().splitlines():
        row = json.loads(line)
        incoming = row["prompt"].rsplit("New incoming conversation:", 1)[1]
        speaker = re.findall(r"user \(([^)]+)\):", incoming)[-1]
        assert speaker in SPEAKERS["train"]
        sid = re.search(r"session_id: (D[0-9]+)", incoming)[1]
        targets = {}
        for a in json.loads(row["completion"])["actions"]:
            md = a["memory"]["metadata"]
            links = md["source_dialogue_ids"]
            # Single-turn facts keep full keys. Merged facts use a summary.
            action = 3 if md.get("source_image_ids") else 1 if len(links) > 1 else 2
            for uid in links:
                if uid.startswith(sid + ":"):
                    targets[uid] = max(action, targets.get(uid, 0))
        mapped[(speaker, sid)] = targets
    assert len(mapped) == 69
    return mapped
