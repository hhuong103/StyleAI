import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.errors import AppError
from app.modules.vell import live_tryon_router as live


def request():
    return Request({"type": "http", "state": {"request_id": "test"}})


def test_unconfigured_status_has_no_secret():
    with patch.object(live, "settings", SimpleNamespace(decart_api_key="")):
        assert live.status(request())["data"].configured is False
        with pytest.raises(AppError) as error:
            asyncio.run(
                live.token(live.StartInput(consent=True), request(), SimpleNamespace(id="1"))
            )
        assert error.value.code == "LIVE_NOT_CONFIGURED"


def test_token_requires_authentication():
    app = FastAPI()
    app.include_router(live.router)

    async def denied():
        from fastapi import HTTPException

        raise HTTPException(401)

    app.dependency_overrides[live.current_user] = denied
    with TestClient(app) as client:
        assert client.post("/live-try-on/token", json={"consent": True}).status_code == 401


def test_scoped_token_and_no_upstream_metadata_leak():
    live._requests.clear()
    response = httpx.Response(
        200,
        json={
            "apiKey": "ephemeral-test",
            "expiresAt": "2026-12-02T12:00:00Z",
            "private": "not returned",
        },
        request=httpx.Request("POST", "https://api.decart.ai/v1/client/tokens"),
    )
    mock = AsyncMock()
    mock.__aenter__.return_value = mock
    mock.post.return_value = response
    with (
        patch.object(
            live,
            "settings",
            SimpleNamespace(decart_api_key="dct_secret", app_origin="http://localhost:3002"),
        ),
        patch.object(live.httpx, "AsyncClient", return_value=mock),
    ):
        output = asyncio.run(
            live.token(live.StartInput(consent=True), request(), SimpleNamespace(id="1"))
        )
    assert output["data"].model_dump() == {
        "apiKey": "ephemeral-test",
        "expiresAt": "2026-12-02T12:00:00Z",
    }
    body = mock.post.call_args.kwargs["json"]
    assert body["allowedModels"] == ["lucy-vton-3.6"]
    assert body["allowedOrigins"] == ["http://localhost:3002"]
    assert body["constraints"]["realtime"]["maxSessionDuration"] == 120


def test_token_limit_and_consent():
    live._requests.clear()
    for _ in range(5):
        live.limit_tokens("test")
    with pytest.raises(AppError) as error:
        live.limit_tokens("test")
    assert error.value.status == 429
    with pytest.raises(ValueError):
        live.StartInput(consent=False)
