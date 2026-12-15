"""Controlled user heterogeneity and delayed evidence, separate from public corpora."""

import json
from functools import cache

from memhelix.evolution.index import Evidence, Question
from memhelix.fixtures import document, swatch
from memhelix.media import PALETTE, decode

from .data import LEARN, PENDING, History, Trial, randomizer

# Probability of measuring the independent latent order color by channel.
# The learner never receives the profile or the true color before feedback.
CHANNELS = ("chat", "image", "document", "outcome")
PROFILES = (
    (0.80, 0.55, 0.32, 0.40),
    (0.25, 0.43, 0.23, 0.94),
    (0.34, 0.29, 0.84, 0.53),
    (0.40, 0.82, 0.37, 0.51),
)
COLORS = tuple(PALETTE)


@cache
def sample(channel, color):
    if channel == "chat":
        body = json.dumps([{"role": "user", "content": f"Draft color {color}"}]).encode()
        text, _ = decode("chat", body, "application/json")
    elif channel == "image":
        body = swatch(color)
        text, _ = decode("image", body, "image/png", "Signed sample")
        if not text.endswith("= " + color):
            raise ValueError("calibration sample was misread")
    elif channel == "document":
        body = document(f"Print quote {color}")
        text, _ = decode("document", body, "application/pdf")
    else:
        body = f"Printer accepted {color}".encode()
        text, _ = decode("outcome", body, "text/plain")
    if color not in text:
        raise ValueError("measurement mismatch")
    return text


def orders(h, split, count, *, offset=0):
    rng = randomizer("studio", h, split)
    rates = PROFILES[h % len(PROFILES)]
    out, trials = [], []
    for i in range(count):
        scope = f"{split[0]}{i}"
        start = offset + 8 * i
        truth = rng.choice(COLORS)
        distractors = [color for color in COLORS if color != truth]
        rng.shuffle(distractors)
        available = rng.random() < 0.72
        when = [1, rng.choice([2, 4]), 0, rng.choice([3, 5]) if available else 7]
        when[2] = 6 - when[1]
        seen = set()
        for j, (channel, prob) in enumerate(zip(CHANNELS, rates)):
            value = truth if rng.random() < prob else distractors[j]
            role = ("user", "offer", "offer", "result")[j]
            out.append(
                Evidence(
                    f"{scope}-{j}", start + when[j], sample(channel, value), value, scope, role
                )
            )
            if when[j] < 6:
                seen.add(value)
        text = rng.choice(
            ("Requested finish", "Final color", "Confirm this print", "Which sample?")
        )
        trial = Question("q" + scope, start + 6, text, scope)
        # A proof-dependent workflow has an explicit hold action before confirmation.
        y = "" if h % len(PROFILES) == 1 and not available else truth
        trials.append(Trial(trial, y, len(seen) > 1))
    return tuple(out), tuple(trials), offset + 8 * count


def studio_history(h, stage):
    samples, training, t = orders(h, "development-" + stage, LEARN)
    more, pending, end = orders(h, "pending-" + stage, PENDING, offset=t)
    return History("studio", h, samples + more, training, pending, end)
