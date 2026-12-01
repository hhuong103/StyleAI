from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.core.schemas import Input

Slot = Literal["INNER_TOP", "OUTERWEAR", "BOTTOM", "FULL_BODY", "SHOES", "BAG", "ACCESSORY"]


class FashionPreferences(Input):
    height_cm: float | None = Field(default=None, ge=100, le=250, allow_inf_nan=False)
    weight_kg: float | None = Field(default=None, ge=25, le=350, allow_inf_nan=False)
    model_name: str | None = Field(default=None, min_length=1, max_length=100)
    age_group: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
        description="Explicit age or age range; 'skip' if declined.",
    )
    outfit_category: (
        Literal["all", "everyday", "athletic", "sleep", "formal", "party", "street"] | None
    ) = None
    occasion: str | None = Field(default=None, min_length=1, max_length=120)
    style: str | None = Field(default=None, min_length=1, max_length=120)
    budget_max: float | None = Field(default=None, ge=0, le=100_000_000, allow_inf_nan=False)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    preferences: str | None = Field(default=None, min_length=1, max_length=500)
    colors: list[Annotated[str, Field(min_length=1, max_length=40)]] | None = Field(
        default=None, max_length=12
    )
    model_presentation: Literal["FEMALE", "MALE", "ANDROGYNOUS"] | None = None


class OutfitReference(Input):
    id: str = Field(min_length=1, max_length=80)
    source: Literal["catalog", "illustrative"]


class ConversationInput(Input):
    model_id: UUID


class ConversationPatch(Input):
    version: int = Field(ge=1)
    studio_version: int | None = Field(default=None, ge=1)
    model_id: UUID | None = None
    fashion_preferences: FashionPreferences | None = None
    recommended_outfits: list[OutfitReference] | None = Field(default=None, max_length=50)
    recommendation_source: Literal["studio", "advisor"] | None = None
    selected_reference: OutfitReference | None = None
    view_category: (
        Literal["all", "everyday", "athletic", "sleep", "formal", "party", "street"] | None
    ) = None


class ContextAction(Input):
    version: int = Field(ge=1)
    studio_version: int | None = Field(default=None, ge=1)
    action: Literal["resolve_reference", "select_outfit", "edit_garment", "keep_garments"]
    outfit_index: int | None = Field(default=None, ge=1, le=50)
    slot: Slot | None = None
    color_code: str | None = Field(
        default=None, min_length=1, max_length=40, pattern=r"^[A-Z0-9_]+$"
    )
    keep_slots: list[Slot] | None = Field(default=None, max_length=7)
    release_slots: list[Slot] | None = Field(default=None, max_length=7)
    replacement_product_id: UUID | None = None
    replacement_variant_id: UUID | None = None

    @model_validator(mode="after")
    def compatible(self):
        if self.action == "edit_garment" and (not self.slot or not self.color_code):
            raise ValueError("A target slot and color are required")
        if (self.replacement_product_id is None) != (self.replacement_variant_id is None):
            raise ValueError("Replacement product and variant must be provided together")
        if self.keep_slots and len(set(self.keep_slots)) != len(self.keep_slots):
            raise ValueError("Duplicate preserved slots")
        if self.release_slots and len(set(self.release_slots)) != len(self.release_slots):
            raise ValueError("Duplicate released slots")
        if set(self.keep_slots or []) & set(self.release_slots or []):
            raise ValueError("Cannot preserve and release the same slot")
        if self.action != "edit_garment" and any(
            v is not None
            for v in (
                self.slot,
                self.color_code,
                self.replacement_product_id,
                self.replacement_variant_id,
            )
        ):
            raise ValueError("Unexpected garment edit fields")
        if self.action in {"select_outfit", "resolve_reference"} and (
            self.keep_slots is not None or self.release_slots is not None
        ):
            raise ValueError("Unexpected preserved slots")
        return self
