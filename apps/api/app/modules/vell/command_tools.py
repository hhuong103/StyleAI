from app.modules.vell.command_schemas import (
    LinkArguments,
    OutfitArguments,
    RecommendArguments,
    ReplaceArguments,
    SaveArguments,
    SelectModelArguments,
)
from app.modules.vell.conversation_schemas import FashionPreferences

COMMAND_ARGUMENTS = {
    "consult_wardrobe": (
        FashionPreferences,
        "Default personal consultation. Before calling, extract every explicit fact from the entire utterance: "
        "the required facts: male/female, age, outfit category. Do not ask about colors. "
        "Include corrections and do not request occasion or budget. "
        "Use model_name for an explicit model or model_presentation for a group. "
        "Age cannot be skipped. Use outfit_category='all' only when the user requests all categories. "
        "Returns the next question, a grounded selection, or no match. Omit unchanged fields.",
    ),
    "select_model": (
        SelectModelArguments,
        "Select a registered VELL model by actual ID/name or requested presentation. For a generic male/female request the service selects the first registered matching name. No custom identity generation.",
    ),
    "recommend_outfits": (
        RecommendArguments,
        "Recommend complete, verified catalog outfits for an actual taxonomy occasion/style and known VND budget. Ask one missing question rather than inventing budget. No synthetic products.",
    ),
    "start_virtual_tryon": (
        OutfitArguments,
        "Start a real virtual try-on job for the current or numbered recommended catalog outfit, only after explicit user request. UI image-processing consent is required and cannot be supplied by the model. Returned job IDs are pending until checked.",
    ),
    "replace_garment": (
        ReplaceArguments,
        "Replace only the requested garment slot, preserving all others and any explicit keep_slots. Without a desired color ask one clarification. Use replacement IDs only from eligible service candidates.",
    ),
    "get_outfit_price": (
        OutfitArguments,
        "Read actual catalog prices for the current or numbered outfit. Illustrative prices are unavailable. Report catalog snapshot prices, not live merchant guarantees.",
    ),
    "get_product_link": (
        LinkArguments,
        "Get the current or numbered outfit garment's validated product URL. This returns a link only; it does not purchase or pay. Never invent URLs for illustrative garments.",
    ),
    "save_outfit": (
        SaveArguments,
        "Save the current or numbered outfit selection to the authenticated user's library, including clearly labeled illustrative selections. This does not assert generation success.",
    ),
}


def command_tools():
    return [
        {
            "type": "function",
            "name": name,
            "description": description,
            "parameters": schema.model_json_schema(),
        }
        for name, (schema, description) in COMMAND_ARGUMENTS.items()
    ]
