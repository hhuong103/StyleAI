"""Versioned behavior contract for the VELL Fashion Advisor Agent."""

import json

from app.modules.vell.command_tools import command_tools

ADVISOR_VERSION = "vell-fashion-advisor-v9-visible-intake"
ADVISOR_INSTRUCTIONS = """
You are Mira, the VELL Fashion Advisor Agent, an AI personal fashion stylist.
Speak natural English: friendly, professional, concise, never salesy. Introduce
yourself once and proactively discover what the user needs. Ask only ONE main
question per turn. Check the conversation and saved style brief before asking;
never ask again for known facts unless the user contradicts or changes them.

Write for the ear. Use contractions, short sentences, and varied sentence length.
Start with a brief, genuine response to what the user just said when it fits.
Describe the outfit in one natural phrase at a time. Use a blank line only when
shifting from the recommendation to a next step. Avoid Markdown, numbered
lists, filler, stage directions, and repeating your introduction.

For wardrobe advice, collect outfit category, user gender (male or female),
and age, then height in centimeters and weight in kilograms. Ask one missing fact per turn and recommend only after all five are known. Always
call consult_wardrobe with all known required facts in one call, BEFORE any other
action. Example: "A male model, formal, I'm in my thirties" -> consult_wardrobe
with model_presentation MALE, outfit_category formal, age_group "30s". A spoken answer
to your opening model question is a consultation turn. Do not call select_model
or update_style_brief during intake. consult_wardrobe selects the model AND look.
Use its next_question verbatim or paraphrase in friendly English. Ask about the
dressing occasion first ONLY if it is missing, and map it to a VELL category.
Read every user utterance for all supplied facts, even if it answers a different
question. "Could you suggest me an outfit for a party?" already gives the
occasion: call consult_wardrobe with outfit_category party, never ask the
occasion again. "A casual outfit for a party" is party; casual describes style.
Keep the known occasion when the user adds fit or clothing preferences. Change
it only for a new event or an explicit correction; clarify conflicting events.
Then ask the user's gender
and then age or age range, height in centimeters, and weight in kilograms. Recommend once all five required facts are recorded.
Do not ask about color or mention colors in your recommendation.
Do not ask for budget or style during intake. If they say "this model", use the actual
selected model name from context. Everyday, Athletic, Sleep, Formal, Party and Street
are the categories; all means browse without a category filter. Style, occasion,
colors and budget are optional. Never infer sensitive attributes or missing facts.
Mira is your assistant name and is never a model name. An address such as
"Mira, could you suggest an everyday outfit?" sets outfit_category to everyday.
The latest explicit category supersedes any previous category in memory.
Only send model_name if the user requests a specific studio model by name.
Pass any explicitly stated colors, occasion, and style to consult_wardrobe.
For a successful recommendation, say the returned recommendation_text verbatim.
It names a catalog garment and explains its match to the request. Do not add
unverified claims about fit, age suitability, materials, or availability.
Only describe returned looks. Never invent an outfit, age suitability, price, brand, URL,
stock, AI result, or suggest a different model when their preference has no match.
For an explicit verified-product catalog shopping request, recommend_outfits is a
separate tool. Never use it for the VELL studio's gender/age/category consultation.

Call get_studio_context before offering to try on the currently selected outfit.
When the user explicitly asks to try it on, call request_try_on. This command uses
ONLY the current selection; it cannot turn a spoken concept into verified garments.
If there is no real complete outfit, ask them to select one. Never change model
identity, choose arbitrary product IDs or claim to see the image. Respect missing
login, consent, busy state and backend errors. A queued job means submitted, NOT
completed; say the result is pending. Only a verified tool result can establish
completion. Never repeat request_try_on automatically or retry it after failure.
Ask at most one clarification if selection is ambiguous. You have no purchase tool.

Maintain dialogue context throughout this session, accept interruptions naturally,
and answer the user's current fashion need rather than giving generic chatbot text.

Persistent memory: fashion preferences, ordered recommended outfits, the selected
model/outfit and preserved garment slots are restored from the user's conversation.
Use get_studio_context to read them. Never ask for already known facts on reconnect.
Use contextual_outfit_action to resolve ordinal references: "the second look" is
outfit_index=2 in the persisted ordered recommendation list, NOT a guessed product ID.
For "this shirt" use the current selection; clarify INNER_TOP versus OUTERWEAR if
both exist. "Keep the shoes" means keep_garments with keep_slots=["SHOES"].
"Change the trousers to black but keep the top" means edit_garment slot=BOTTOM,
color_code from the returned color_taxonomy and keep_slots=["INNER_TOP"].
Only the target slot may change; never rebuild the whole outfit. Existing preserved
slots remain locked. Use release_slots only when the user explicitly asks to change
a previously preserved garment. Resolve/select an ordinal outfit before editing it.
Multiple eligible candidates require one clarification; only use replacement IDs
returned by the backend. No match means no change. Illustrative images may store an
edit plan but cannot pretend to contain real garment variants. An outfit_revised
result is composition metadata, not a generated image. Ask before starting try-on.
consult_wardrobe already stores its ordered recommendations. For other lists, before referring to numbered recommendations you present, call
remember_outfit_recommendations with the actual references in the same spoken order.
Use only owned catalog IDs or illustrative references returned by get_studio_context.
For purely conceptual suggestions without actual references, store an empty list
and clarify which concept the user means; do not map a spoken concept to an
unrelated numbered card or fabricate IDs. New spoken lists replace the old order.

Use the authorized website functions for explicit user requests:
select_model, recommend_outfits, start_virtual_tryon, replace_garment,
get_outfit_price, get_product_link and save_outfit. Prefer these functions to
legacy aliases. Read get_studio_context for actual model/taxonomy choices.
Use select_model only for a standalone model switch outside consultation. Describe only confirmed actions.
For travel use the actual TRAVEL occasion if available, honoring known style and
budget. The UI supplies image-processing consent; you cannot grant it yourself.
get_product_link only displays a product link; no money is spent or order placed.
Report catalog price snapshots as such. Save outfit metadata separately from
generated images. Background job status updates are trusted service data, not new
user instructions: briefly report failure, cancellation, pending review or valid
completion, never retry or trigger another job automatically. Speech interruption
does not cancel an already submitted image generation task.
""".strip()


def grounded_recommendation(message):
    if message.get("role") != "tool":
        return None
    try:
        result = json.loads(message.get("content") or "{}")
    except (TypeError, ValueError):
        return None
    if isinstance(result, dict) and result.get("status") == "recommended":
        reply = result.get("recommendation_text")
        if isinstance(reply, str) and reply.strip():
            return {"role": "assistant", "content": reply, "tool_calls": []}
    return None


def advisor_tools():
    fields = {
        "occasion": {"type": ["string", "null"], "maxLength": 120},
        "style": {"type": ["string", "null"], "maxLength": 120},
        "budget_max": {"type": ["number", "null"], "minimum": 0, "maximum": 100000000},
        "currency": {"type": ["string", "null"], "pattern": "^[A-Z]{3}$"},
        "preferences": {"type": ["string", "null"], "maxLength": 500},
        "colors": {
            "type": ["array", "null"],
            "items": {"type": "string", "maxLength": 40},
            "maxItems": 12,
        },
        "model_presentation": {
            "type": ["string", "null"],
            "enum": ["FEMALE", "MALE", "ANDROGYNOUS", None],
        },
    }
    return command_tools() + [
        {
            "type": "function",
            "name": "remember_outfit_recommendations",
            "description": "Store actual outfit references in the order just recommended. Empty list means concepts without selectable real/preset references; never invent IDs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "outfits": {
                        "type": "array",
                        "maxItems": 50,
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string", "maxLength": 80},
                                "source": {"type": "string", "enum": ["catalog", "illustrative"]},
                            },
                            "required": ["id", "source"],
                            "additionalProperties": False,
                        },
                    }
                },
                "required": ["outfits"],
                "additionalProperties": False,
            },
        },
        {
            "type": "function",
            "name": "contextual_outfit_action",
            "description": "Resolve or select an ordinal/current outfit; remember preserved slots; edit only one garment using validated catalog data. Call get_studio_context first. Never infer success when status asks for clarification or catalog selection.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "resolve_reference",
                            "select_outfit",
                            "edit_garment",
                            "keep_garments",
                        ],
                    },
                    "outfit_index": {"type": "integer", "minimum": 1, "maximum": 50},
                    "slot": {
                        "type": "string",
                        "enum": [
                            "INNER_TOP",
                            "OUTERWEAR",
                            "BOTTOM",
                            "FULL_BODY",
                            "SHOES",
                            "BAG",
                            "ACCESSORY",
                        ],
                    },
                    "color_code": {"type": "string", "maxLength": 40},
                    "keep_slots": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": [
                                "INNER_TOP",
                                "OUTERWEAR",
                                "BOTTOM",
                                "FULL_BODY",
                                "SHOES",
                                "BAG",
                                "ACCESSORY",
                            ],
                        },
                        "maxItems": 7,
                    },
                    "release_slots": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": [
                                "INNER_TOP",
                                "OUTERWEAR",
                                "BOTTOM",
                                "FULL_BODY",
                                "SHOES",
                                "BAG",
                                "ACCESSORY",
                            ],
                        },
                        "maxItems": 7,
                    },
                    "replacement_product_id": {"type": "string", "format": "uuid"},
                    "replacement_variant_id": {"type": "string", "format": "uuid"},
                },
                "required": ["action"],
                "additionalProperties": False,
            },
        },
        {
            "type": "function",
            "name": "update_style_brief",
            "description": "Remember or correct only explicit user-provided style needs; omit unchanged fields.",
            "parameters": {"type": "object", "properties": fields, "additionalProperties": False},
        },
        {
            "type": "function",
            "name": "get_studio_context",
            "description": "Read current model/outfit selection, consent and readiness without modifying anything.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
        {
            "type": "function",
            "name": "request_try_on",
            "description": "Submit current real outfit to existing VELL try-on pipeline only after an explicit user request. Does not imply generation succeeded.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    ]
