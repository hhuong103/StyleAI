"""Function calling uses isolated fixture products and a test-only image provider."""

import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from test_vell_conversation import conversation as memory_fixture  # noqa: F401
from test_vell_domain import Provider
from test_vell_domain import studio as studio_fixture  # noqa: F401

from app.db.models import Product, TryOnJob, User, Variant
from app.main import app
from app.modules.auth.security import current_user
from app.modules.vell.advisor import advisor_tools
from app.modules.vell.domain_models import Composition, JobBinding, ModelPreset, SavedOutfit
from app.modules.vell.worker import run_once


def test_party_intake_http_roundtrip_preserves_context_and_next_question(commands, monkeypatch):
    from app.modules.vell import voice_service

    env, command = commands
    client, _, _, _, _, _, memory, base = env
    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(voice_service.settings, vell_voice_enabled=True, vell_voice_provider="local"),
    )
    voice_service._attempts.clear()
    history = []
    for text, question in [
        (
            "could you suggest me an outfit for a party",
            "Should I match outfits for male or female?",
        ),
        ("female", "How old are you, or what age range should I use?"),
        ("I am 28", "What is your height in centimeters?"),
        ("I want a comfortable outfit", "What is your height in centimeters?"),
        ("165 cm", "What is your weight in kilograms?"),
    ]:
        history.append({"role": "user", "content": text})
        response = client.post(
            "/api/v1/vell/voice/turns/chat",
            json={
                "conversation_id": memory["session_id"],
                "messages": history,
            },
        )
        assert response.status_code == 200, response.text
        proposal = response.json()["data"]
        call = proposal["tool_calls"][0]
        args = json.loads(call["function"]["arguments"])
        assert args["outfit_category"] == "party"
        response, _ = command(call["function"]["name"], args)
        assert response.status_code == 200, response.text
        output = response.json()["data"]
        assert output["next_question"] == question
        assert client.get(base).json()["data"]["fashion_preferences"]["outfit_category"] == "party"
        # Exercise the reply endpoint too, including providers that might
        # otherwise restart their intake script after the tool result.
        reply = client.post(
            "/api/v1/vell/voice/turns/chat",
            json={
                "conversation_id": memory["session_id"],
                "messages": [
                    *history,
                    proposal,
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(
                            {"status": output["status"], "next_question": question}
                        ),
                    },
                ],
            },
        )
        assert reply.status_code == 200, reply.text
        assert reply.json()["data"]["content"] == question
        history.append({"role": "assistant", "content": question})


@pytest.fixture
def commands(request):
    env = request.getfixturevalue("memory_fixture")
    client, _, _, _, _, _, _, base = env

    def call(name, arguments, key=None, payload=None):
        saved = client.get(base).json()["data"]
        data = payload or {
            "version": saved["version"],
            "studio_version": saved["studio_version"],
            "command": {"name": name, "arguments": arguments},
        }
        return client.post(
            base + "/commands", headers={"Idempotency-Key": key or str(uuid4())}, json=data
        ), data

    return env, call


def test_seven_functions_are_declared_without_model_granted_consent():
    tools = {tool["name"]: tool for tool in advisor_tools()}
    names = {
        "select_model",
        "recommend_outfits",
        "start_virtual_tryon",
        "replace_garment",
        "get_outfit_price",
        "get_product_link",
        "save_outfit",
    }
    assert names <= tools.keys()
    assert (
        "consent_external_processing"
        not in tools["start_virtual_tryon"]["parameters"]["properties"]
    )
    assert all(tools[name]["parameters"]["additionalProperties"] is False for name in names)


@pytest.mark.parametrize(
    "utterance, category",
    [
        ("could you suggest me an outfit for sporty", "athletic"),
        ("could you suggest me an outfit for sleeping", "sleep"),
        ("could you suggest me an outfit for a party", "party"),
        ("Something for shopping", "everyday"),
        ("Streetwear please", "street"),
    ],
)
def test_new_occasion_replaces_formal_outfit_through_complete_intake(commands, utterance, category):
    from app.modules.vell import voice_service
    from app.modules.vell.domain_models import WardrobeLook
    from app.modules.vell.wardrobe import install_looks

    env, command = commands
    client, factory, _, models, _, _, _, base = env
    with factory() as db:
        model = db.get(ModelPreset, models[1]["model_id"])
        model.name = "Alex"
        install_looks(db, model.id, "Alex")
        db.commit()
    # Start with the reported stale category, then finish every remaining fact.
    response, _ = command("consult_wardrobe", {"outfit_category": "formal"})
    assert response.status_code == 200
    history = []
    for text in [utterance, "male", "35", "180 cm", "75 kg"]:
        saved = client.get(base).json()["data"]
        history.append({"role": "user", "content": text})
        proposal = asyncio.run(voice_service.chat(history, saved))
        call = proposal["tool_calls"][0]["function"]
        args = json.loads(call["arguments"])
        assert args["outfit_category"] == category
        response, _ = command(call["name"], args)
        assert response.status_code == 200, response.text
        result = response.json()["data"]
        history.append({"role": "assistant", "content": result.get("next_question", "")})
    assert result["status"] == "recommended"
    saved = client.get(base).json()["data"]
    assert saved["fashion_preferences"]["outfit_category"] == category
    assert saved["conversation_state"]["view_category"] == category
    assert saved["selected_outfit_id"] == f"alex-{category}"
    assert f"a {category} outfit" in result["recommendation_text"]
    with factory() as db:
        for item in result["outfits"]:
            look = db.get(WardrobeLook, (saved["selected_model_id"], item["id"]))
            assert category in look.categories


def test_select_model_uses_registered_identity_and_invalidates_old_context(commands):
    env, call = commands
    _, _, _, models, _, _, _, _ = env
    response, _ = call("select_model", {"presentation": "MALE"})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "model_selected"
    assert str(data["model"]["model_id"]) == models[1]["model_id"]
    assert data["conversation"]["selected_outfit_id"] is None
    assert data["conversation"]["recommended_outfits"] == []
    assert call("select_model", {"model_id": str(uuid4())})[0].status_code == 404
    assert (
        call("select_model", {"presentation": "MALE", "model_id": models[0]["model_id"]})[
            0
        ].status_code
        == 404
    )


def test_recommend_uses_real_service_and_known_budget(commands):
    env, call = commands
    _, factory, identity, _, _, _, _, _ = env
    response, _ = call(
        "recommend_outfits", {"occasion": "DAILY", "style": "CASUAL", "preferred_colors": []}
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "recommended"
    assert data["outfits"]
    assert data["conversation"]["recommended_outfit_ids"] == [
        item["outfit_id"] for item in data["outfits"]
    ]
    with factory() as db:
        assert all(
            db.get(Composition, item["outfit_id"]).user_id == identity.id
            for item in data["outfits"]
        )
        assert db.scalar(select(func.count()).select_from(TryOnJob)) == 0


def test_no_available_inventory_is_not_a_fake_recommendation(commands):
    env, call = commands
    _, factory, _, _, _, _, _, _ = env
    with factory() as db:
        for variant in db.scalars(select(Variant)):
            variant.available = False
        db.commit()
    response, _ = call(
        "recommend_outfits", {"occasion": "DAILY", "style": "CASUAL", "preferred_colors": []}
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["status"] == "no_verified_outfits"
    assert response.json()["data"]["outfits"] == []


def test_replace_is_idempotent_and_changes_only_requested_slot(commands):
    env, call = commands
    client, factory, _, _, _, original, _, base = env
    key = str(uuid4())
    response, payload = call(
        "replace_garment",
        {"slot": "BOTTOM", "color_code": "BLACK", "keep_slots": ["INNER_TOP", "SHOES"]},
        key=key,
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "outfit_revised"
    before = {item["slot"]: item["variant_id"] for item in original["garments"]}
    after = {item["slot"]: item["variant_id"] for item in data["outfit"]["garments"]}
    assert before["BOTTOM"] != after["BOTTOM"]
    assert all(before[slot] == after[slot] for slot in before if slot != "BOTTOM")
    replay = client.post(base + "/commands", headers={"Idempotency-Key": key}, json=payload)
    assert replay.status_code == 200
    assert replay.json()["data"] == data
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Composition)) == 3
    payload["command"]["arguments"]["color_code"] = "WHITE"
    assert (
        client.post(base + "/commands", headers={"Idempotency-Key": key}, json=payload).status_code
        == 409
    )


def test_prices_and_links_come_from_selected_eligible_variants(commands):
    env, call = commands
    _, factory, _, _, _, outfit, _, _ = env
    response, _ = call("get_outfit_price", {})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total_price_vnd"] == 400 and data["currency"] == "VND"
    assert data["live_merchant_price_verified"] is False
    response, _ = call("get_product_link", {"slot": "OUTERWEAR"})
    assert response.status_code == 200
    product = response.json()["data"]["product"]
    jacket = next(item for item in outfit["garments"] if item["slot"] == "OUTERWEAR")
    with factory() as db:
        assert product["url"] == db.get(Product, jacket["product_id"]).product_url
        db.get(Variant, jacket["variant_id"]).available = False
        db.commit()
    assert call("get_product_link", {"slot": "OUTERWEAR"})[0].status_code == 409
    assert call("get_outfit_price", {})[0].status_code == 409


def test_save_outfit_is_persistent_and_readable_in_owned_library(commands):
    env, call = commands
    client, factory, _, _, _, outfit, _, _ = env
    response, _ = call("save_outfit", {"name": "Test-only saved selection"})
    assert response.status_code == 200, response.text
    saved = response.json()["data"]["saved_outfit"]
    again, _ = call("save_outfit", {})
    assert again.json()["data"]["saved_outfit"]["saved_outfit_id"] == saved["saved_outfit_id"]
    assert client.get("/api/v1/vell/saved-outfits").json()["data"] == [saved]
    detail = client.get(f"/api/v1/vell/saved-outfits/{saved['saved_outfit_id']}").json()["data"]
    assert detail["outfit"]["outfit_id"] == outfit["outfit_id"]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(SavedOutfit)) == 1
        assert db.scalar(select(func.count()).select_from(TryOnJob)) == 0
    assert (
        client.delete(f"/api/v1/vell/saved-outfits/{saved['saved_outfit_id']}").status_code == 204
    )


def test_illustrative_save_has_no_fabricated_price_link_or_inference(commands):
    env, call = commands
    client, factory, _, _, _, _, memory, base = env
    with factory() as db:
        db.get(ModelPreset, memory["selected_model_id"]).name = "Han Seo-yeon"
        db.commit()
    client.patch(
        base,
        json={
            "version": memory["version"],
            "selected_reference": {"id": "street", "source": "illustrative"},
        },
    )
    for name, args, expected in [
        ("get_outfit_price", {}, "price_unavailable"),
        ("get_product_link", {"slot": "OUTERWEAR"}, "verified_link_unavailable"),
        (
            "start_virtual_tryon",
            {"consent_external_processing": True},
            "catalog_selection_required",
        ),
        ("save_outfit", {}, "saved"),
    ]:
        response, _ = call(name, args)
        assert response.status_code == 200, response.text
        assert response.json()["data"]["status"] == expected


def test_start_tryon_creates_real_job_and_reports_valid_completion(commands):
    env, call = commands
    client, factory, _, _, _, outfit, _, base = env
    key = str(uuid4())
    response, payload = call(
        "start_virtual_tryon", {"outfit_index": 2, "consent_external_processing": True}, key=key
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    job_id = data["job_id"]
    assert data["job_status"] == "QUEUED" and data["generation_complete"] is False
    with factory() as db:
        binding = db.get(JobBinding, job_id)
        assert binding.outfit_id == outfit["outfit_id"]
        assert binding.model_id == data["conversation"]["selected_model_id"]
    assert (
        client.post(base + "/commands", headers={"Idempotency-Key": key}, json=payload).json()[
            "data"
        ]["job_id"]
        == job_id
    )
    status = client.get(base + f"/jobs/{job_id}").json()["data"]
    assert status["status"] == "QUEUED" and status["generation_complete"] is False
    asyncio.run(run_once(factory, lambda _: Provider()))
    status = client.get(base + f"/jobs/{job_id}").json()["data"]
    assert status["status"] == "SUCCEEDED" and status["generation_complete"] is True
    assert status["review_status"] == "UNREVIEWED" and status["result_ready"] is False
    with factory() as db:
        db.get(TryOnJob, job_id).result = {}
        db.commit()
    status = client.get(base + f"/jobs/{job_id}").json()["data"]
    assert status["status"] == "invalid_result" and status["generation_complete"] is False


def test_consent_versions_unknown_actions_and_cross_user_are_enforced(commands):
    env, call = commands
    client, factory, _, _, _, _, memory, base = env
    assert call("start_virtual_tryon", {})[0].status_code == 422
    assert call("start_virtual_tryon", {"consent_external_processing": False})[0].status_code == 422
    assert call("execute_sql", {"sql": "test"})[0].status_code == 422
    assert call("select_model", {"presentation": "MALE", "admin": True})[0].status_code == 422
    stale = {
        "version": 999,
        "studio_version": memory["studio_version"],
        "command": {"name": "save_outfit", "arguments": {}},
    }
    assert call("save_outfit", {}, payload=stale)[0].status_code == 409
    with factory() as db:
        other = User(email="command-other@example.com", password_hash="test")
        db.add(other)
        db.commit()
        other_id = other.id
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(id=other_id, role="USER")
    assert client.get(base).status_code == 404
    assert (
        client.post(
            base + "/commands",
            headers={"Idempotency-Key": str(uuid4())},
            json={
                "version": memory["version"],
                "studio_version": memory["studio_version"],
                "command": {"name": "save_outfit", "arguments": {}},
            },
        ).status_code
        == 404
    )


def test_tryon_failure_stale_selection_and_foreign_session_are_honest(commands):
    env, call = commands
    client, factory, _, models, _, _, _, base = env
    response, _ = call("start_virtual_tryon", {"consent_external_processing": True})
    job_id = response.json()["data"]["job_id"]
    with factory() as db:
        job = db.get(TryOnJob, job_id)
        job.status = "FAILED"
        job.error = {"code": "TEST_PROVIDER_FAILURE", "message": "Test-only failure"}
        db.commit()
    status = client.get(base + f"/jobs/{job_id}").json()["data"]
    assert status["status"] == "FAILED" and status["generation_complete"] is False
    assert status["error"]["code"] == "TEST_PROVIDER_FAILURE"
    another = client.post(
        "/api/v1/vell/conversations", json={"model_id": models[0]["model_id"]}
    ).json()["data"]
    assert (
        client.get(f"/api/v1/vell/conversations/{another['session_id']}/jobs/{job_id}").status_code
        == 404
    )
    call("select_model", {"presentation": "MALE"})
    assert client.get(base + f"/jobs/{job_id}").json()["data"]["status"] == "stale"


def test_start_third_outfit_binds_job_to_third_not_previous_selection(commands):
    env, call = commands
    client, factory, _, _, first, second, memory, base = env
    garments = [
        {"slot": item["slot"], "product_id": item["product_id"], "variant_id": item["variant_id"]}
        for item in first["garments"]
    ]
    third = client.post(
        "/api/v1/vell/outfits/compose",
        json={"name": "Test-only third outfit", "garments": garments},
    ).json()["data"]
    client.patch(
        base,
        json={
            "version": memory["version"],
            "recommended_outfits": [
                {"id": look["outfit_id"], "source": "catalog"} for look in [first, second, third]
            ],
            "recommendation_source": "advisor",
        },
    )
    response, _ = call(
        "start_virtual_tryon", {"outfit_index": 3, "consent_external_processing": True}
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["conversation"]["selected_outfit_id"] == third["outfit_id"]
    with factory() as db:
        assert db.get(JobBinding, data["job_id"]).outfit_id == third["outfit_id"]


def test_wardrobe_consultation_collects_then_selects_one_model(commands):
    from app.modules.vell.domain_models import WardrobeLook
    from app.modules.vell.wardrobe import install_looks

    env, call = commands
    client, factory, _, models, _, _, _, base = env
    with factory() as db:
        for model, name in zip(models, ("Han Seo-yeon", "Alex"), strict=True):
            db.get(ModelPreset, model["model_id"]).name = name
            install_looks(db, model["model_id"], name)
        alex = db.get(ModelPreset, models[1]["model_id"])
        roster_model = ModelPreset(
            name="Roster test model",
            presentation="MALE",
            display_age=43,
            asset_key=alex.asset_key,
            asset_hash=alex.asset_hash,
            license_note=alex.license_note,
        )
        db.add(roster_model)
        db.flush()
        roster_id = roster_model.id
        db.add(
            WardrobeLook(
                model_id=roster_id,
                look_id=f"model-{roster_id}",
                label="Everyday studio look",
                categories=["everyday"],
                garments=[],
            )
        )
        db.commit()

    def consult(arguments):
        response, _ = call("consult_wardrobe", arguments)
        assert response.status_code == 200, response.text
        return response.json()["data"]

    assert "occasion" in consult({})["next_question"]
    assert "male or female" in consult({"outfit_category": "formal"})["next_question"]
    assert (
        "age range"
        in consult({"model_presentation": "MALE", "outfit_category": "formal"})["next_question"]
    )
    assert consult({"age_group": "skip"})["status"] == "clarification_required"
    assert "height" in consult({"age_group": "35"})["next_question"]
    assert "weight" in consult({"height_cm": 175})["next_question"]
    chosen = consult({"weight_kg": 70, "colors": None})
    assert chosen["status"] == "recommended"
    assert chosen["model_age"] == 35
    assert chosen["outfit_category"] == "formal"
    assert "catalog lists" in chosen["recommendation_text"]
    assert "category you requested" in chosen["recommendation_text"]
    saved = client.get(base).json()["data"]
    assert saved["fashion_preferences"]["age_group"] == "35"
    assert saved["selected_model_id"] == models[1]["model_id"]
    assert saved["selected_outfit_id"] == "alex-formal"
    assert saved["conversation_state"]["view_category"] == "formal"
    assert consult({"model_presentation": "ANDROGYNOUS"})["status"] == "clarification_required"
    assert client.get(base).json()["data"]["selected_outfit_id"] == "alex-formal"
    chosen = consult({"model_presentation": "MALE", "age_group": "43"})
    assert chosen["conversation"]["selected_outfit_id"] == "alex-formal"
    chosen = consult({"outfit_category": "everyday", "model_name": " Mira "})
    assert chosen["status"] == "recommended"
    assert chosen["outfit_category"] == "everyday"
    assert chosen["conversation"]["selected_outfit_id"] == f"model-{roster_id}"
    chosen = consult(
        {
            "model_name": "Han Seo-yeon",
            "model_presentation": "FEMALE",
            "age_group": "30s",
            "outfit_category": "party",
            "colors": ["sage"],
        }
    )
    assert chosen["outfits"]
    assert chosen["conversation"]["selected_outfit_id"] == "sage"
    assert "sage" not in chosen["recommendation_text"].lower()
    assert chosen["conversation"]["selected_model_id"] == models[0]["model_id"]
    assert chosen["matched_on"] == ["model_presentation", "age", "outfit_category"]
    # Follow actual utterances through parsing, command execution and persisted
    # selection. A matching response label alone does not prove the outfit changed.
    from app.modules.vell.local_voice import _consultation_arguments

    for utterance, category in [
        ("Every day please", "everyday"),
        ("For working out", "athletic"),
        ("For sleeping", "sleep"),
        ("For an interview", "formal"),
        ("Party instead of formal", "party"),
        ("Streetwear please", "street"),
    ]:
        saved = client.get(base).json()["data"]
        chosen = consult(_consultation_arguments(utterance, saved))
        assert chosen["status"] == "recommended"
        saved = client.get(base).json()["data"]
        assert saved["fashion_preferences"]["outfit_category"] == category
        assert saved["conversation_state"]["view_category"] == category
        with factory() as db:
            from sqlalchemy import select

            look = db.scalar(
                select(WardrobeLook).where(
                    WardrobeLook.model_id == saved["selected_model_id"],
                    WardrobeLook.look_id == saved["selected_outfit_id"],
                )
            )
            assert look is not None
            assert category in look.categories
