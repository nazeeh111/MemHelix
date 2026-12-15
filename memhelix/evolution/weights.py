"""Fixed supervised starting logits, separate from retractable customer learning."""

import json
from importlib.resources import files

from .gates import Rule
from .index import PROGRAMS, STATES


def supervised():
    obj = json.loads(files(__package__).joinpath("prior.json").read_text("utf8"))
    if tuple(obj["programs"]) != PROGRAMS or len(obj["weights"]) != STATES:
        raise ValueError("incompatible program vocabulary")
    return Rule(tuple(tuple(v) for v in obj["weights"]), **obj["update"])
