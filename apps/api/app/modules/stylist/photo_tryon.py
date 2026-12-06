"""Photo try-on. Inputs and outputs stay in memory; only FASHN processes them."""

import asyncio
import base64
import io
from urllib.parse import quote

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.errors import AppError


class PhotoInput(BaseModel):
    person: str = Field(max_length=12_000_000)
    garment: str = Field(max_length=12_000_000)
    consent: bool


def normalize_image(value: str) -> str:
    try:
        prefix, encoded = value.split(",", 1)
        if prefix not in {
            "data:image/jpeg;base64",
            "data:image/png;base64",
            "data:image/webp;base64",
        }:
            raise ValueError()
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > 8_000_000:
            raise ValueError()
        with Image.open(io.BytesIO(raw)) as source:
            if source.width * source.height > 20_000_000 or min(source.size) < 128:
                raise ValueError()
            image = ImageOps.exif_transpose(source).convert("RGBA")
            image.thumbnail((2048, 2048))
            background = Image.new("RGB", image.size, "white")
            background.paste(image, mask=image.getchannel("A"))
            output = io.BytesIO()
            background.save(output, "JPEG", quality=95)
        return "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode()
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError):
        raise AppError(
            422,
            "PHOTO_INVALID",
            "Ảnh cần là JPEG, PNG hoặc WebP, tối thiểu 128px và tối đa 8MB / 20 megapixel.",
        ) from None


async def generate_photo(body: PhotoInput, user_id: str) -> dict:
    if not body.consent:
        raise AppError(422, "CONSENT_REQUIRED", "Cần đồng ý xử lý ảnh trước khi tạo.")
    if not settings.fashn_api_key:
        raise AppError(503, "PHOTO_NOT_CONFIGURED", "Chưa kết nối dịch vụ thử đồ bằng ảnh FASHN.")
    person = normalize_image(body.person)
    garment = normalize_image(body.garment)
    from app.modules.vell.live_tryon_router import limit_tokens

    limit_tokens("photo:" + user_id)
    try:
        async with httpx.AsyncClient(timeout=40) as client:
            headers = {"Authorization": f"Bearer {settings.fashn_api_key}"}
            response = await client.post(
                "https://api.fashn.ai/v1/run",
                headers=headers,
                json={
                    "model_name": "tryon-max",
                    "inputs": {
                        "model_image": person,
                        "product_image": garment,
                        "resolution": "2k",
                        "generation_mode": "quality",
                        "num_images": 1,
                        "output_format": "png",
                        "return_base64": True,
                    },
                },
            )
            response.raise_for_status()
            job = response.json().get("id")
            if not isinstance(job, str) or len(job) > 200:
                raise ValueError()
            async with asyncio.timeout(180):
                while True:
                    await asyncio.sleep(2)
                    response = await client.get(
                        f"https://api.fashn.ai/v1/status/{quote(job, safe='')}", headers=headers
                    )
                    response.raise_for_status()
                    payload = response.json()
                    if payload.get("status") == "completed":
                        output = payload.get("output", [])
                        if (
                            not output
                            or not isinstance(output[0], str)
                            or not output[0].startswith("data:image/png;base64,")
                        ):
                            raise ValueError()
                        return {"image": output[0], "provider": "FASHN", "model": "tryon-max"}
                    if payload.get("status") in {"failed", "canceled", "cancelled"}:
                        raise AppError(
                            422,
                            "PHOTO_FAILED",
                            "Không tạo được ảnh. Hãy dùng ảnh rõ người, ít che khuất và ảnh trang phục rõ nét.",
                        )
    except TimeoutError:
        raise AppError(
            504,
            "PHOTO_TIMEOUT",
            "Dịch vụ đang xử lý lâu hơn dự kiến. Tác vụ có thể vẫn tính phí; tránh bấm tạo lại ngay.",
        ) from None
    except (httpx.HTTPError, ValueError, KeyError):
        raise AppError(
            502,
            "PHOTO_PROVIDER_ERROR",
            "Không kết nối được FASHN. Kiểm tra API key, tín dụng và quyền truy cập Try-On Max.",
        ) from None
