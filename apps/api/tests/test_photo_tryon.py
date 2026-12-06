import asyncio
import base64
import io
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PIL import Image

from app.core.errors import AppError
from app.modules.stylist import photo_tryon as photo


def test_normalizes_and_rejects_invalid_inputs():
    output = io.BytesIO()
    Image.new("RGB", (256, 256), "white").save(output, "PNG")
    value = "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()
    assert photo.normalize_image(value).startswith("data:image/jpeg;base64,")
    for invalid in [
        "https://example.com/image.png",
        "data:image/png;base64,bad",
        "data:text/html;base64,eA==",
    ]:
        with pytest.raises(AppError):
            photo.normalize_image(invalid)


def test_requires_consent_and_configuration():
    with patch.object(photo, "settings", SimpleNamespace(fashn_api_key="")):
        with pytest.raises(AppError) as error:
            asyncio.run(
                photo.generate_photo(photo.PhotoInput(person="x", garment="x", consent=True), "u")
            )
        assert error.value.code == "PHOTO_NOT_CONFIGURED"
        with pytest.raises(AppError) as error:
            asyncio.run(
                photo.generate_photo(photo.PhotoInput(person="x", garment="x", consent=False), "u")
            )
        assert error.value.code == "CONSENT_REQUIRED"
