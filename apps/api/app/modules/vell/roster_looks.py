"""Illustrative outfit metadata for the fictional Asian model roster."""

import json
from functools import cache
from pathlib import Path


@cache
def _designs():
    return json.loads(
        Path(__file__).with_name("roster-looks.json").read_text(encoding="utf-8")
    )


def roster_looks(model):
    if not model.asset_key.startswith("uploads/vell-models/asian-roster/"):
        return []
    key = f"{model.presentation.lower()}-{model.display_age}"
    return _designs().get(key, [])
