"""Conversation and revision tests use isolated test-only inventory, never merchant data."""

from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_vell_domain import studio as studio_fixture  # noqa: F401
from test_vell_domain import verified_outfit

from app.db.models import Color, Product, ProductImage, TryOnJob, User, Variant
from app.main import app
from app.modules.auth.security import current_user
from app.modules.vell import voice_service
from app.modules.vell.domain_models import CompositionItem, StudioSession


@pytest.fixture
def conversation(request):
    client, factory, identity, garments, models, _ = request.getfixturevalue("studio_fixture")
    first = verified_outfit(client, garments)
    with factory() as db:
        db.add(Color(code="WHITE", label="White", hex="#ffffff", family="NEUTRAL"))
        db.add(Color(code="BEIGE", label="Beige", hex="#cbbda7", family="NEUTRAL"))
        original = db.get(Product, garments[2]["product_id"])
        white = Product(
            product_code="CONVERSATION_TEST_WHITE",
            name="Test-only white trousers",
            category_code="PANTS",
            color_code="WHITE",
            base_price_vnd=100,
            price_source="REAL",
            source="test-fixture-only",
            product_url="https://shopee.vn/test-fixture-i.123.55",
            images=[
                ProductImage(
                    storage_key=original.images[0].storage_key, alt_text="Test-only fixture"
                )
            ],
            variants=[Variant(sku="CONV_WHITE_M", size_code="M")],
        )
        db.add(white)
        db.flush()
        white_item = {"slot": "BOTTOM", "product_id": white.id, "variant_id": white.variants[0].id}
        db.commit()
    second = verified_outfit(
        client, [white_item if item["slot"] == "BOTTOM" else item for item in garments]
    )
    response = client.post("/api/v1/vell/conversations", json={"model_id": models[0]["model_id"]})
    assert response.status_code == 201, response.text
    memory = response.json()["data"]
    base = f"/api/v1/vell/conversations/{memory['session_id']}"
    refs = [{"id": look["outfit_id"], "source": "catalog"} for look in [first, second]]
    memory = client.patch(
        base,
        json={
            "version": 1,
            "recommended_outfits": refs,
            "selected_reference": refs[1],
            "fashion_preferences": {
                "occasion": "date",
                "style": "Korean",
                "colors": ["white", "beige"],
                "budget_max": 1500000,
                "currency": "VND",
            },
        },
    ).json()["data"]
    return client, factory, identity, models, first, second, memory, base


def test_persistent_ordered_context_and_partial_preferences(conversation):
    client, _, _, models, first, second, memory, base = conversation
    loaded = client.get(base).json()["data"]
    assert loaded == memory
    assert loaded["selected_model_id"] == models[0]["model_id"]
    assert loaded["selected_model_presentation"] == "FEMALE"
    assert loaded["recommended_outfit_ids"] == [first["outfit_id"], second["outfit_id"]]
    resolved = client.post(
        base + "/actions",
        json={"version": memory["version"], "action": "resolve_reference", "outfit_index": 2},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["data"]["reference"]["id"] == second["outfit_id"]
    updated = client.patch(
        base, json={"version": memory["version"], "fashion_preferences": {"budget_max": 1200000}}
    ).json()["data"]
    assert updated["fashion_preferences"] == {
        **memory["fashion_preferences"],
        "budget_max": 1200000,
    }
    assert (
        client.post(
            base + "/actions",
            json={"version": memory["version"], "action": "select_outfit", "outfit_index": 1},
        ).status_code
        == 409
    )
    assert client.get(base).json()["data"]["selected_outfit_id"] == second["outfit_id"]
    assert (
        client.post(
            base + "/actions",
            json={"version": updated["version"], "action": "resolve_reference", "outfit_index": 3},
        ).status_code
        == 422
    )


def test_change_only_trousers_preserves_top_shoes_and_original(conversation):
    client, factory, _, _, _, second, memory, base = conversation
    result = client.post(
        base + "/actions",
        json={
            "version": memory["version"],
            "action": "edit_garment",
            "slot": "BOTTOM",
            "color_code": "BLACK",
            "keep_slots": ["INNER_TOP", "SHOES"],
        },
    )
    assert result.status_code == 200, result.text
    body = result.json()["data"]
    assert body["status"] == "outfit_revised"
    assert body["outfit"]["revision"] == second["revision"] + 1
    before = {item["slot"]: (item["product_id"], item["variant_id"]) for item in second["garments"]}
    after = {
        item["slot"]: (item["product_id"], item["variant_id"])
        for item in body["outfit"]["garments"]
    }
    assert before["BOTTOM"] != after["BOTTOM"]
    for slot in ("INNER_TOP", "OUTERWEAR", "SHOES"):
        assert before[slot] == after[slot]
    with factory() as db:
        assert {
            item.slot: (item.product_id, item.variant_id)
            for item in db.scalars(
                select(CompositionItem).where(CompositionItem.outfit_id == second["outfit_id"])
            )
        } == before
        assert db.get(Product, after["BOTTOM"][0]).color_code == "BLACK"
    saved = client.get(base).json()["data"]
    assert saved["selected_outfit_id"] == body["outfit"]["outfit_id"]
    assert saved["recommended_outfit_ids"][1] == body["outfit"]["outfit_id"]
    assert saved["conversation_state"]["preserved_slots"] == ["INNER_TOP", "SHOES"]
    assert saved["conversation_state"]["pending_edit"] is None
    locked = client.post(
        base + "/actions",
        json={
            "version": saved["version"],
            "action": "edit_garment",
            "slot": "SHOES",
            "color_code": "BLACK",
        },
    )
    assert locked.status_code == 409
    assert locked.json()["error"]["code"] == "GARMENT_PRESERVED"


def test_external_studio_version_is_guarded(conversation):
    client, factory, _, _, _, _, memory, base = conversation
    with factory() as db:
        db.get(StudioSession, memory["studio_session_id"]).version += 1
        db.commit()
    result = client.patch(
        base,
        json={
            "version": memory["version"],
            "studio_version": memory["studio_version"],
            "fashion_preferences": {"style": "stale"},
        },
    )
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "STUDIO_VERSION_CONFLICT"
    assert client.get(base).json()["data"]["fashion_preferences"]["style"] == "Korean"


def test_spoken_recommendation_order_and_concepts_do_not_use_unrelated_cards(conversation):
    client, _, _, _, first, second, memory, base = conversation
    saved = client.patch(
        base,
        json={
            "version": memory["version"],
            "recommended_outfits": [
                {"id": second["outfit_id"], "source": "catalog"},
                {"id": first["outfit_id"], "source": "catalog"},
            ],
            "recommendation_source": "advisor",
        },
    ).json()["data"]
    result = client.post(
        base + "/actions",
        json={"version": saved["version"], "action": "resolve_reference", "outfit_index": 2},
    ).json()["data"]
    assert result["reference"]["id"] == first["outfit_id"]
    saved = client.patch(
        base,
        json={
            "version": saved["version"],
            "recommended_outfits": [],
            "recommendation_source": "advisor",
        },
    ).json()["data"]
    assert (
        client.post(
            base + "/actions",
            json={"version": saved["version"], "action": "resolve_reference", "outfit_index": 2},
        ).status_code
        == 422
    )
    assert client.get(base).json()["data"]["selected_outfit_id"] == second["outfit_id"]


@pytest.mark.parametrize("blocked_by", ["stock", "budget"])
def test_no_replacement_when_stock_or_budget_excludes_it(conversation, blocked_by):
    client, factory, _, _, first, second, memory, base = conversation
    if blocked_by == "stock":
        item = next(item for item in first["garments"] if item["slot"] == "BOTTOM")
        with factory() as db:
            db.get(Variant, item["variant_id"]).available = False
            db.commit()
    else:
        memory = client.patch(
            base, json={"version": memory["version"], "fashion_preferences": {"budget_max": 1}}
        ).json()["data"]
    result = client.post(
        base + "/actions",
        json={
            "version": memory["version"],
            "action": "edit_garment",
            "slot": "BOTTOM",
            "color_code": "BLACK",
        },
    )
    assert result.json()["data"]["status"] == "no_verified_match"
    assert result.json()["data"]["conversation"]["selected_outfit_id"] == second["outfit_id"]


def test_no_inventory_match_remembers_constraints_without_fabricating_outfit(conversation):
    client, _, _, _, _, second, memory, base = conversation
    result = client.post(
        base + "/actions",
        json={
            "version": memory["version"],
            "action": "edit_garment",
            "slot": "BOTTOM",
            "color_code": "BEIGE",
            "keep_slots": ["SHOES"],
        },
    )
    assert result.status_code == 200
    body = result.json()["data"]
    assert body["status"] == "no_verified_match"
    assert body["conversation"]["selected_outfit_id"] == second["outfit_id"]
    assert body["conversation"]["conversation_state"]["pending_edit"]["color_code"] == "BEIGE"
    assert "outfit" not in body
    assert body["candidates"] == []


def test_selected_model_change_clears_dependent_state_and_job(conversation):
    client, factory, identity, models, _, _, memory, base = conversation
    with factory() as db:
        job = TryOnJob(
            user_id=identity.id,
            idempotency_key=str(uuid4()),
            request_hash="0" * 64,
            provider="test",
            payload={},
        )
        db.add(job)
        db.flush()
        db.get(StudioSession, memory["studio_session_id"]).active_job_id = job.id
        db.commit()
    assert client.get(base).json()["data"]["current_try_on_job_id"] == job.id
    updated = client.patch(
        base, json={"version": memory["version"], "model_id": models[1]["model_id"]}
    )
    assert updated.status_code == 200
    body = updated.json()["data"]
    assert body["selected_model_id"] == models[1]["model_id"]
    assert body["selected_outfit_id"] is None
    assert body["current_try_on_job_id"] is None
    assert body["recommended_outfit_ids"] == []
    assert body["fashion_preferences"] == memory["fashion_preferences"]


def test_authorization_validation_and_no_cross_user_references(conversation):
    client, factory, identity, _, first, _, memory, base = conversation
    with factory() as db:
        other = User(email="conversation-other@example.com", password_hash="test")
        db.add(other)
        db.commit()
        other_id = other.id
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(id=other_id, role="ADMIN")
    assert client.get(base).status_code == 404
    assert (
        client.patch(
            base, json={"version": memory["version"], "fashion_preferences": {"style": "stolen"}}
        ).status_code
        == 404
    )
    # Another user's compositions cannot enter the ordered reference list.
    own = client.post(
        "/api/v1/vell/conversations", json={"model_id": memory["selected_model_id"]}
    ).json()["data"]
    assert (
        client.patch(
            f"/api/v1/vell/conversations/{own['session_id']}",
            json={
                "version": 1,
                "recommended_outfits": [{"id": first["outfit_id"], "source": "catalog"}],
            },
        ).status_code
        == 404
    )
    app.dependency_overrides[current_user] = lambda: identity
    for patch in [
        {"current_try_on_job_id": str(uuid4())},
        {"fashion_preferences": {"colors": ["x" * 41]}},
        {"fashion_preferences": {"brand_price": 123}},
        {"recommended_outfits": [{"id": first["outfit_id"], "source": "catalog"}] * 2},
    ]:
        assert client.patch(base, json={"version": memory["version"], **patch}).status_code == 422
    assert (
        client.post(
            base + "/actions",
            json={"version": memory["version"], "action": "edit_garment", "color_code": "BLACK"},
        ).status_code
        == 422
    )


def test_illustrative_context_keeps_reference_and_pending_edit_honest(conversation):
    client, factory, _, _, _, _, memory, base = conversation
    # Give this isolated preset the name of an existing supported illustrative model.
    from app.modules.vell.domain_models import ModelPreset

    with factory() as db:
        db.get(ModelPreset, memory["selected_model_id"]).name = "Han Seo-yeon"
        db.commit()
    refs = [{"id": "denim", "source": "illustrative"}, {"id": "cream", "source": "illustrative"}]
    saved = client.patch(
        base,
        json={
            "version": memory["version"],
            "recommended_outfits": refs,
            "selected_reference": refs[1],
        },
    ).json()["data"]
    action = client.post(
        base + "/actions",
        json={
            "version": saved["version"],
            "action": "edit_garment",
            "slot": "BOTTOM",
            "color_code": "BLACK",
            "keep_slots": ["INNER_TOP", "SHOES"],
        },
    ).json()["data"]
    assert action["status"] == "catalog_selection_required"
    assert action["conversation"]["selected_outfit_id"] == "cream"
    assert action["conversation"]["conversation_state"]["pending_edit"]["slot"] == "BOTTOM"
    assert action["conversation"]["current_try_on_job_id"] is None


def test_realtime_restores_owned_memory_without_exposing_other_users(conversation, monkeypatch):
    client, _, _, _, _, _, memory, _ = conversation
    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(voice_service.settings, openai_api_key="test", vell_voice_enabled=True),
    )
    voice_service._attempts.clear()
    received = []

    class Provider:
        async def connect(self, offer, memory=None):
            received.append(memory)
            return offer

    app.dependency_overrides[voice_service.get_provider] = lambda: Provider()
    sdp = "v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n"
    result = client.post(
        "/api/v1/vell/voice/sessions", json={"sdp": sdp, "conversation_id": memory["session_id"]}
    )
    assert result.status_code == 200, result.text
    assert received[0]["fashion_preferences"]["budget_max"] == 1500000
    assert received[0]["selected_outfit_id"] == memory["selected_outfit_id"]
    assert (
        client.post(
            "/api/v1/vell/voice/sessions", json={"sdp": sdp, "conversation_id": str(uuid4())}
        ).status_code
        == 404
    )
