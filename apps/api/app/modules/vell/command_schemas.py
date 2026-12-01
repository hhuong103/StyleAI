from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.core.schemas import Input
from app.modules.vell.conversation_schemas import FashionPreferences, Slot


class SelectModelArguments(Input):
    model_id: UUID | None = None
    model_name: str | None = Field(default=None, min_length=1, max_length=100)
    presentation: Literal["FEMALE", "MALE", "ANDROGYNOUS"] | None = None

    @model_validator(mode="after")
    def required_selector(self):
        if not any((self.model_id, self.model_name, self.presentation)):
            raise ValueError("Provide an actual model identifier, name or presentation")
        return self


class RecommendArguments(Input):
    occasion: str = Field(min_length=1, max_length=40, pattern=r"^[A-Z0-9_]+$")
    style: str | None = Field(default=None, min_length=1, max_length=40, pattern=r"^[A-Z0-9_]+$")
    budget_max_vnd: int | None = Field(default=None, gt=0, le=100000000)
    preferred_colors: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=12
    )


class OutfitArguments(Input):
    outfit_index: int | None = Field(default=None, ge=1, le=50)


class TryOnArguments(OutfitArguments):
    # Set only by the UI from its image-processing checkbox, not by the AI schema.
    consent_external_processing: Literal[True]


class ReplaceArguments(OutfitArguments):
    slot: Slot
    color_code: str | None = Field(
        default=None, min_length=1, max_length=40, pattern=r"^[A-Z0-9_]+$"
    )
    keep_slots: list[Slot] = Field(default_factory=list, max_length=7)
    release_slots: list[Slot] = Field(default_factory=list, max_length=7)
    replacement_product_id: UUID | None = None
    replacement_variant_id: UUID | None = None

    @model_validator(mode="after")
    def replacement_pair(self):
        if (self.replacement_product_id is None) != (self.replacement_variant_id is None):
            raise ValueError("Product and variant must be provided together")
        return self


class LinkArguments(OutfitArguments):
    slot: Slot


class SaveArguments(OutfitArguments):
    name: str | None = Field(default=None, min_length=1, max_length=120)


class SelectModelCommand(Input):
    name: Literal["select_model"]
    arguments: SelectModelArguments


class ConsultCommand(Input):
    name: Literal["consult_wardrobe"]
    arguments: FashionPreferences


class RecommendCommand(Input):
    name: Literal["recommend_outfits"]
    arguments: RecommendArguments


class TryOnCommand(Input):
    name: Literal["start_virtual_tryon"]
    arguments: TryOnArguments


class ReplaceCommand(Input):
    name: Literal["replace_garment"]
    arguments: ReplaceArguments


class PriceCommand(Input):
    name: Literal["get_outfit_price"]
    arguments: OutfitArguments


class LinkCommand(Input):
    name: Literal["get_product_link"]
    arguments: LinkArguments


class SaveCommand(Input):
    name: Literal["save_outfit"]
    arguments: SaveArguments


class CommandInput(Input):
    version: int = Field(ge=1)
    studio_version: int = Field(ge=1)
    command: Annotated[
        SelectModelCommand
        | ConsultCommand
        | RecommendCommand
        | TryOnCommand
        | ReplaceCommand
        | PriceCommand
        | LinkCommand
        | SaveCommand,
        Field(discriminator="name"),
    ]
