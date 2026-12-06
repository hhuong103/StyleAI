"""Consult the model-bound, pre-styled VELL wardrobe."""

import json
import re
from pathlib import Path

from sqlalchemy import select

from app.modules.vell import conversation_service as memory
from app.modules.vell.conversation_schemas import ConversationPatch
from app.modules.vell.domain_models import ModelPreset, WardrobeLook


def requested_age(value):
    numbers = [int(number) for number in re.findall(r"\d{1,3}", value or "")]
    if not numbers:
        return None
    if len(numbers) > 1:
        return sum(numbers[:2]) / 2
    age = numbers[0]
    return age + 5 if re.search(r"\b\d{2}s\b", value or "", re.IGNORECASE) else age


def install_looks(db, model_id, name):
    manifest = json.loads(Path(__file__).with_name("wardrobe-v1.json").read_text(encoding="utf8"))
    for entry in manifest.get(name, []):
        if not db.get(WardrobeLook, (model_id, entry["look_id"])):
            db.add(WardrobeLook(model_id=model_id, **entry))


def consult_wardrobe(db, row, args, user, key):
    changes = args.model_dump(exclude_unset=True)
    if (changes.get("model_name") or "").strip().casefold() == "mira":
        changes.pop("model_name")
    saved_prefs = row.fashion_preferences
    if (saved_prefs.get("model_name") or "").strip().casefold() == "mira":
        saved_prefs = {**saved_prefs, "model_name": None}
    if changes.get("model_presentation") and not changes.get("model_name"):
        changes["model_name"] = None
    if changes.get("model_name") and not changes.get("model_presentation"):
        changes["model_presentation"] = None
    prefs = {**saved_prefs, **changes}
    row.fashion_preferences = prefs
    row.version += 1

    def report(status, **fields):
        db.flush()
        return {"status": status, **fields, "conversation": memory.snapshot(db, row)}

    category = prefs.get("outfit_category")
    if not category or category == "all":
        return report(
            "clarification_required",
            next_question="What occasion are you dressing for: everyday, athletic, sleep, formal, party or street?",
        )
    if prefs.get("model_presentation") not in {"MALE", "FEMALE"}:
        return report(
            "clarification_required",
            next_question="Should I match outfits for male or female?",
        )
    studio = memory.studio_for(db, row)
    candidates = select(ModelPreset).where(ModelPreset.id.in_(select(WardrobeLook.model_id)))
    if prefs.get("model_name"):
        candidates = candidates.where(ModelPreset.name == prefs["model_name"])
    if prefs.get("model_presentation"):
        candidates = candidates.where(ModelPreset.presentation == prefs["model_presentation"])
    age_group = prefs.get("age_group")
    if not age_group or age_group.casefold() == "skip":
        return report(
            "clarification_required",
            next_question="How old are you, or what age range should I use?",
        )
    target_age = requested_age(age_group)
    if not prefs.get("height_cm"):
        return report("clarification_required", next_question="What is your height in centimeters?")
    if not prefs.get("weight_kg"):
        return report("clarification_required", next_question="What is your weight in kilograms?")
    if target_age is None:
        return report(
            "clarification_required",
            next_question="Please give me an age or age range, such as 25 or thirties.",
        )
    presets = list(db.scalars(candidates.where(ModelPreset.display_age.is_not(None))))
    presets.sort(
        key=lambda candidate: (
            abs(candidate.display_age - target_age),
            candidate.id != studio.model_id,
            candidate.name,
        )
    )
    if not presets:
        if prefs.get("model_name"):
            question = (
                f"I couldn't match {prefs['model_name']} to a VELL model with age details for "
                f"your {category} request. Would you prefer a male or female model?"
            )
        else:
            presentation = (
                prefs["model_presentation"].lower().replace("androgynous", "gender-neutral")
            )
            question = (
                f"I couldn't find a {presentation} VELL model with age details for "
                f"your {category} request. Would you prefer another model presentation?"
            )
        return report("no_matching_model", next_question=question)
    looks_by_model = {}
    for look in db.scalars(
        select(WardrobeLook)
        .where(WardrobeLook.model_id.in_([preset.id for preset in presets]))
        .order_by(WardrobeLook.look_id)
    ):
        if category == "all" or category in look.categories:
            looks_by_model.setdefault(look.model_id, []).append(look)
    if not looks_by_model:
        return report("no_matching_outfits")

    colors = prefs.get("colors") or []
    terms = [*colors, prefs.get("style"), prefs.get("occasion")]

    def matches(term, description):
        return bool(
            term and re.search(rf"\b{re.escape(term.casefold())}\b", description.casefold())
        )

    def score(look):
        description = " ".join([look.label, *look.garments, *look.categories]).casefold()
        return sum(matches(term, description) for term in terms)

    eligible = [candidate for candidate in presets if candidate.id in looks_by_model]
    nearest_age = min(abs(candidate.display_age - target_age) for candidate in eligible)
    nearest = [
        candidate
        for candidate in eligible
        if abs(candidate.display_age - target_age) == nearest_age
    ]
    preset = max(nearest, key=lambda candidate: max(map(score, looks_by_model[candidate.id])))
    looks = looks_by_model[preset.id]

    looks.sort(key=score, reverse=True)
    first = looks[0]
    detail = first.garments[0] if first.garments else None
    recommendation = f"I've selected a {category} outfit for {preset.name}."
    recommendation += (
        f" I've selected a {preset.presentation.lower()} model aged {preset.display_age}"
        + (
            ", the closest available age for this category."
            if preset.display_age != target_age
            else ", matching your age."
        )
    )
    if detail:
        detail = re.sub(
            r"\b(?:black|white|beige|grey|gray|navy|blue|green|red|brown|pink|purple|ivory|sage|yellow|orange|cream|silver|gold|charcoal|olive|burgundy|lavender|camel|khaki|light|dark)\b",
            "",
            detail,
            flags=re.IGNORECASE,
        )
        detail = " ".join(detail.split())
        if detail:
            recommendation += f" The catalog lists {detail.lower()} in this look."
    if category != "all":
        recommendation += f" This look is listed under {category}, the category you requested."
    else:
        recommendation += (
            f" This look is listed for {preset.name}, whose catalog age is {preset.display_age}."
        )
    refs = [{"id": look.look_id, "source": "illustrative"} for look in looks]
    saved = memory.patch(
        db,
        row,
        ConversationPatch(
            version=row.version,
            model_id=preset.id,
            view_category=category,
            recommended_outfits=refs,
            recommendation_source="advisor",
            selected_reference=refs[0],
        ),
    )
    return {
        "status": "recommended",
        "model_name": preset.name,
        "model_age": preset.display_age,
        "requested_age": age_group,
        "outfit_category": category,
        "recommendation_text": recommendation,
        "outfits": [
            {"id": look.look_id, "label": look.label, "garments": look.garments} for look in looks
        ],
        "matched_on": ["model_presentation", "age", "outfit_category"],
        "conversation": saved,
    }
