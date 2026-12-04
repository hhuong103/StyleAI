"""Curated rack assets keyed by the existing catalog Product.id.

Only dedicated, hanger-free transparent PNGs belong in arAsset. Catalog images
are deliberately never inferred to be AR-ready. Replace the empty manifest with
verified assets when available; a DB-backed provider can keep this same contract.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class GarmentMetadata(BaseModel):
    slot: Literal["top", "bottom", "outerwear", "dress", "shoes"]
    x: float = Field(ge=0, le=100)
    y: float = Field(ge=0, le=100)
    width: float = Field(gt=0, le=100)
    anchorX: float = Field(default=50, ge=0, le=100)
    anchorY: float = Field(default=50, ge=0, le=100)
    zIndex: int = Field(default=1, ge=0, le=10)


class RackAssets(BaseModel):
    frontImage: str | None = None
    leftImage: str | None = None
    rightImage: str | None = None
    arAsset: str | None = None
    metadata: GarmentMetadata | None = None
    tryOnEnabled: bool = False

    @model_validator(mode="after")
    def validate_assets(self):
        for url in (self.frontImage, self.leftImage, self.rightImage, self.arAsset):
            if url and (not url.startswith(("/media/", "/images/")) or ".." in url or "\\" in url):
                raise ValueError("Rack assets must use local /media/ or /images/ paths")
        if self.tryOnEnabled and (not self.arAsset or not self.metadata):
            raise ValueError("Enabled try-on requires a dedicated asset and metadata")
        if self.arAsset and not self.arAsset.lower().endswith(".png"):
            raise ValueError("AR assets must be transparent, hanger-free PNG files")
        return self


@lru_cache(maxsize=1)
def asset_manifest() -> dict[str, RackAssets]:
    data = json.loads(Path(__file__).with_name("rack-assets.json").read_text(encoding="utf-8"))
    return {product_id: RackAssets.model_validate(value) for product_id, value in data.items()}


def rack_assets(product_id: str) -> dict:
    return asset_manifest().get(str(product_id), RackAssets()).model_dump()
