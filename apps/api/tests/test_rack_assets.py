import pytest
from pydantic import ValidationError

from app.modules.catalog.rack_assets import RackAssets, rack_assets


def test_unknown_product_never_infers_ar_asset():
    assert rack_assets("missing-product")["tryOnEnabled"] is False
    assert rack_assets("missing-product")["arAsset"] is None


@pytest.mark.parametrize(
    "fields",
    [
        {"tryOnEnabled": True},
        {"arAsset": "/media/garment.jpg"},
        {"frontImage": "https://example.com/image.png"},
        {"arAsset": "/media/../private.png"},
        {"metadata": {"slot": "top", "x": 101, "y": 50, "width": 30}},
    ],
)
def test_invalid_assets_rejected(fields):
    with pytest.raises(ValidationError):
        RackAssets.model_validate(fields)


def test_verified_asset_contract():
    value = RackAssets.model_validate(
        {
            "arAsset": "/media/uploads/garment.png",
            "tryOnEnabled": True,
            "metadata": {"slot": "top", "x": 50, "y": 35, "width": 40},
        }
    )
    assert value.metadata.anchorX == 50
    assert value.model_dump()["metadata"]["slot"] == "top"
