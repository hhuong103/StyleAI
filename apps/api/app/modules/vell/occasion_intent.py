"""Bounded occasion keywords: specific phrases beat embedded generic words."""

import json
import re
import unicodedata
from pathlib import Path

VOCABULARY = json.loads(Path(__file__).with_name("occasion-vocabulary.json").read_text("utf-8"))


def normalize_occasion_text(text):
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[-–—]", " ", text.replace("’", "'")))


NEGATION = re.compile(
    r"\b(?:not|no|never|avoid|except|without|don't want|do not want|instead of|rather than)"
    r"\s+(?:(?:a|an|the|any|something|for|to|wear|really|too)\s+){0,3}$"
)
PATTERNS = [
    (category, kind, re.compile(rf"\b{re.escape(term)}s?\b"))
    for category, groups in VOCABULARY.items()
    for kind, terms in groups.items()
    for term in terms
]


def occasion_category(text):
    """Return a category, 'all' for conflicting/rejected mentions, or None."""
    text = normalize_occasion_text(text)
    categories, events = set(), set()
    mentioned = False
    for clause in re.split(r"[,;.!?]|\b(?:but|instead(?! of)|rather(?! than))\b", text):
        matches = [
            (match.start(), match.end(), category, kind)
            for category, kind, pattern in PATTERNS
            for match in pattern.finditer(clause)
        ]
        for start, end, category, kind in matches:
            # "office party" is party, "slumber party" is sleep,
            # "running errands" is everyday, "business casual" is formal.
            if any(a <= start and b >= end and b - a > end - start for a, b, _, _ in matches):
                continue
            mentioned = True
            if NEGATION.search(clause[:start]):
                continue
            categories.add(category)
            if kind == "occasions":
                events.add(category)
    if len(events) == 1 and not re.search(r"\b(?:or|either)\b", text):
        categories = events
    return next(iter(categories)) if len(categories) == 1 else "all" if mentioned else None
