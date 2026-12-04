"""Short-lived, authenticated credentials for Decart's video-to-video V-TON.

Camera frames go directly from the browser to Decart over WebRTC. This API
never receives them. Wire format verified against @decartai/sdk 0.2.14.
"""

import threading
import time
from collections import defaultdict, deque
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.core.errors import AppError, result
from app.core.schemas import Envelope
from app.db.models import User
from app.modules.auth.security import current_user

router = APIRouter(prefix="/live-try-on", tags=["VELL Live Try-On"])
MODEL = "lucy-vton-3.6"
MAX_SESSION_SECONDS = 120
_requests: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


class LiveStatus(BaseModel):
    configured: bool
    provider: str = "Decart"
    model: str = MODEL
    maxSessionSeconds: int = MAX_SESSION_SECONDS


class StartInput(BaseModel):
    consent: Literal[True]


class LiveToken(BaseModel):
    apiKey: str = Field(min_length=1)
    expiresAt: str


def limit_tokens(user_id: str):
    now = time.monotonic()
    with _lock:
        # Prune idle users as well as the current bucket, bounding memory.
        for key in list(_requests):
            bucket = _requests[key]
            while bucket and bucket[0] <= now - 3600:
                bucket.popleft()
            if not bucket:
                del _requests[key]
        bucket = _requests[user_id]
        if len(bucket) >= 20 or sum(t > now - 60 for t in bucket) >= 5:
            raise AppError(429, "LIVE_RATE_LIMITED", "Bạn đã mở quá nhiều phiên. Hãy thử lại sau.")
        bucket.append(now)


@router.get("/status", response_model=Envelope[LiveStatus])
def status(request: Request):
    return result(request, LiveStatus(configured=bool(settings.decart_api_key)))


@router.post("/token", response_model=Envelope[LiveToken])
async def token(body: StartInput, request: Request, user: User = Depends(current_user)):
    if not settings.decart_api_key:
        raise AppError(503, "LIVE_NOT_CONFIGURED", "Live AI chưa được kích hoạt trên máy chủ.")
    limit_tokens(str(user.id))
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                "https://api.decart.ai/v1/client/tokens",
                headers={"X-API-KEY": settings.decart_api_key},
                json={
                    "expiresIn": 60,
                    "allowedModels": [MODEL],
                    "allowedOrigins": [settings.app_origin],
                    "constraints": {"realtime": {"maxSessionDuration": MAX_SESSION_SECONDS}},
                },
            )
        if response.status_code in {401, 403}:
            raise AppError(503, "LIVE_PROVIDER_AUTH", "Máy chủ chưa có quyền truy cập Live AI.")
        if response.status_code == 402:
            raise AppError(503, "LIVE_PROVIDER_CREDITS", "Tài khoản Live AI cần bổ sung tín dụng.")
        response.raise_for_status()
        credential = LiveToken.model_validate(response.json())
        if credential.apiKey == settings.decart_api_key or credential.apiKey.startswith("dct_"):
            raise ValueError("Expected an ephemeral credential")
    except (httpx.HTTPError, ValueError, ValidationError):
        # Never return/log upstream bodies, headers, credentials or camera data.
        raise AppError(
            502, "LIVE_PROVIDER_UNAVAILABLE", "Không thể kết nối Live AI. Hãy thử lại."
        ) from None
    return result(request, credential)
