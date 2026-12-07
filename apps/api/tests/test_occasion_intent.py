import json
from pathlib import Path

import pytest

from app.modules.vell.occasion_intent import VOCABULARY, occasion_category

MODULE = Path(__file__).parents[1] / "app/modules/vell"
EXAMPLES = json.loads((MODULE / "occasion-examples.json").read_text("utf-8"))


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example["text"])
def test_paraphrased_occasion(example):
    assert occasion_category(example["text"]) == example["category"]


@pytest.mark.parametrize(
    "category, keyword",
    [
        (category, keyword)
        for category, groups in VOCABULARY.items()
        for terms in groups.values()
        for keyword in terms
    ],
)
def test_every_keyword_in_natural_request(category, keyword):
    assert occasion_category(f"Could you suggest an outfit for {keyword}?") == category


@pytest.mark.parametrize("name", ["occasion-vocabulary.json", "occasion-examples.json"])
def test_web_uses_the_same_vocabulary_and_examples(name):
    web = Path(__file__).parents[2] / "web/src/components/vell/assistant" / name
    if not web.exists():
        pytest.skip("Standalone API build; cross-app parity is checked in the repository")
    assert json.loads(web.read_text("utf-8")) == json.loads((MODULE / name).read_text("utf-8"))
