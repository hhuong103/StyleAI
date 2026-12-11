from dataclasses import replace
from unittest.mock import Mock, call

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.demo import check_demo_request
from app.core.errors import AppError
from app.demo import main as start_demo
from app.main import app


@pytest.fixture
def demo_settings():
    return replace(
        settings,
        demo_mode=True,
        gemini_api_key="",
        fashn_api_key="",
        decart_api_key="",
        openai_api_key="",
        openrouter_api_key="",
        vell_voice_enabled=False,
    )


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/stylist/photo-try-on",
        "/api/v1/stylist/virtual-try-on/",
        "/api/v1/vell/voice/turns/transcribe",
        "/api/v1/vell/live-try-on/token",
        "/api/v1/vell/try-on",
        "/api/v1/vell/try-ons",
        "/api/v1/vell/try-on-results/example/segmentation",
        "/api/v1/vell/conversations/example/commands",
        "/api/v1/admin/uploads/images",
        "/api/v1/products",
    ],
)
def test_demo_rejects_expensive_requests_before_body_or_database(monkeypatch, demo_settings, path):
    monkeypatch.setattr("app.main.settings", demo_settings)
    with TestClient(app, raise_server_exceptions=True) as client:
        response = client.post(path, content=b"invalid body")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DEMO_FEATURE_DISABLED"


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/v1/products"),
        ("GET", "/api/v1/vell/voice/config"),
        ("POST", "/api/v1/auth/register"),
        ("POST", "/api/v1/stylist/plan"),
        ("POST", "/api/v1/vell/saved-looks"),
        ("PATCH", "/api/v1/vell/preferences"),
    ],
)
def test_demo_preserves_account_and_non_ai_features(method, path):
    check_demo_request(method, path)


def test_normal_mode_keeps_existing_csrf_protection(monkeypatch):
    monkeypatch.setattr("app.main.settings", replace(settings, demo_mode=False))
    with TestClient(app) as client:
        response = client.post("/api/v1/stylist/photo-try-on", json={})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "INVALID_ORIGIN"


def test_demo_requires_no_paid_ai_credentials(demo_settings):
    with pytest.raises(RuntimeError, match="AI keys"):
        replace(demo_settings, gemini_api_key="test-key").validate()


def test_demo_blocks_catalog_writes():
    with pytest.raises(AppError):
        check_demo_request("PATCH", "/api/v1/products/example")


@pytest.mark.parametrize("scheme", ["postgres://", "postgresql://"])
def test_startup_migrates_then_seeds_and_uses_assigned_port(monkeypatch, demo_settings, scheme):
    import os
    import sys

    monkeypatch.setenv("STYLEAI_DEMO", "true")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", scheme + "demo:example@db:5432/demo")
    monkeypatch.setenv("PORT", "9876")
    monkeypatch.setattr(
        "app.core.config.settings",
        replace(
            demo_settings,
            app_env="production",
            app_origin="https://demo.example.com",
            database_url="postgresql+psycopg://demo:example@db:5432/demo",
            secret="demo-test-secret-with-at-least-32-characters",
        ),
    )
    run = Mock()
    execute = Mock()
    monkeypatch.setattr("app.demo.subprocess.run", run)
    monkeypatch.setattr("app.demo.os.execv", execute)
    start_demo()
    assert os.environ["DATABASE_URL"].startswith("postgresql+psycopg://")
    assert run.call_args_list == [
        call([sys.executable, "-m", "alembic", "upgrade", "head"], check=True),
        call([sys.executable, "-m", "app.seed", "demo"], check=True),
    ]
    command = execute.call_args.args[1]
    assert command[command.index("--port") + 1] == "9876"
    assert command[command.index("--workers") + 1] == "1"


def test_startup_rejects_non_demo_environment_before_migration(monkeypatch):
    monkeypatch.delenv("STYLEAI_DEMO", raising=False)
    run = Mock()
    monkeypatch.setattr("app.demo.subprocess.run", run)
    with pytest.raises(SystemExit, match="STYLEAI_DEMO"):
        start_demo()
    run.assert_not_called()
