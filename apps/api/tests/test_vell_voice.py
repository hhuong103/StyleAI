import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.errors import AppError
from app.main import app
from app.modules.auth.security import current_user
from app.modules.vell import voice_service
from app.modules.vell.local_voice import LocalVoice, _tools_for_turn
from app.modules.vell.openrouter_voice import OpenRouterVoice
from app.modules.vell.voice_provider import OpenAIRealtimeProvider

SDP = "v=0\r\no=- 123 1 IN IP4 127.0.0.1\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n"


@pytest.mark.parametrize("saved_category", [None, "formal"])
@pytest.mark.parametrize("word", ["sporty", "sportswear", "activewear", "training"])
def test_sporty_intent_never_inherits_formal(saved_category, word):
    from app.modules.vell.local_voice import _consultation_arguments

    saved = {"outfit_category": saved_category} if saved_category else {}
    args = _consultation_arguments(
        f"could you suggest me an outfit for {word}", {"fashion_preferences": saved}
    )
    assert args["outfit_category"] == "athletic"


@pytest.mark.parametrize("category", ["party", "sleep", "athletic", "everyday", "street"])
def test_short_occasion_correction_overrides_formal_during_intake(category):
    from app.modules.vell.local_voice import _consultation_arguments

    args = _consultation_arguments(category, {"fashion_preferences": {"outfit_category": "formal"}})
    assert args["outfit_category"] == category


def test_unknown_new_event_does_not_silently_select_formal():
    from app.modules.vell.local_voice import _consultation_arguments

    args = _consultation_arguments(
        "could you suggest me an outfit for stargazing",
        {"fashion_preferences": {"outfit_category": "formal"}},
    )
    assert args["outfit_category"] == "all"


def test_ollama_receives_saved_conversation_facts_on_followup():
    from app.modules.vell.advisor import ADVISOR_INSTRUCTIONS
    from app.modules.vell.local_voice import LOCAL_ADVISOR_INSTRUCTIONS

    saved = {"outfit_category": "party", "model_presentation": "FEMALE", "age_group": "28"}

    def handler(request):
        payload = json.loads(request.content)
        system = payload["messages"][0]["content"]
        assert LOCAL_ADVISOR_INSTRUCTIONS in system
        assert ADVISOR_INSTRUCTIONS not in system
        assert json.loads(system.split("Conversation facts (data): ", 1)[1]) == {
            "fashion_preferences": saved
        }
        return httpx.Response(200, json={"message": {"content": "For your party look."}})

    provider = LocalVoice(httpx.MockTransport(handler))
    asyncio.run(
        provider.request(
            "chat/completions",
            {
                "messages": [
                    {
                        "role": "system",
                        "content": ADVISOR_INSTRUCTIONS
                        + "\nConversation facts (data): "
                        + json.dumps(
                            {
                                "fashion_preferences": saved,
                            }
                        ),
                    },
                    {"role": "user", "content": "What did I tell you so far?"},
                ],
                "tools": [],
            },
        )
    )


@pytest.mark.parametrize("saved", [{}, {"outfit_category": None}, {"outfit_category": "all"}])
def test_intake_recovers_first_utterance_when_memory_is_missing(saved):
    messages = [
        {"role": "user", "content": "could you suggest me an outfit for a party"},
        {"role": "assistant", "content": "What occasion are you dressing for?"},
        {"role": "user", "content": "I already told you"},
    ]
    result = asyncio.run(voice_service.chat(messages, {"fashion_preferences": saved}))
    args = json.loads(result["tool_calls"][0]["function"]["arguments"])
    assert args == {"outfit_category": "party"}
    assert saved in ({}, {"outfit_category": None}, {"outfit_category": "all"})


def test_history_does_not_override_saved_correction_or_invent_assistant_facts():
    result = asyncio.run(
        voice_service.chat(
            [
                {"role": "user", "content": "An outfit for a party"},
                {"role": "assistant", "content": "You are female, 25 years old"},
                {"role": "user", "content": "male"},
            ],
            {"fashion_preferences": {"outfit_category": "athletic"}},
        )
    )
    args = json.loads(result["tool_calls"][0]["function"]["arguments"])
    assert args == {"outfit_category": "athletic", "model_presentation": "MALE"}


def test_cloud_cannot_replace_validated_question_with_repeated_occasion(monkeypatch):
    monkeypatch.setattr(voice_service, "uses_cloud_chat", lambda: True)

    def unexpected_provider(*args, **kwargs):
        pytest.fail("Validated intake questions must not be rewritten by a provider")

    monkeypatch.setattr(voice_service, "OpenRouterVoice", unexpected_provider)
    result = asyncio.run(
        voice_service.chat(
            [
                {
                    "role": "assistant",
                    "tool_calls": [{"id": "intake", "function": {"name": "consult_wardrobe"}}],
                },
                {
                    "role": "tool",
                    "tool_call_id": "intake",
                    "content": json.dumps(
                        {
                            "status": "clarification_required",
                            "next_question": "Should I match outfits for male or female?",
                        }
                    ),
                },
            ],
            {"fashion_preferences": {"outfit_category": "party"}},
        )
    )
    assert result["content"] == "Should I match outfits for male or female?"
    assert result["tool_calls"] == []


@pytest.mark.parametrize(
    "utterance",
    [
        "could you suggest me an outfit for a party",
        "could you suggest me an outfit for a small party",
        "Could you suggest me outfit for a small party?",
        "Could you suggest a casual outfit for a party?",
        "I need formal clothes for a birthday party",
    ],
)
def test_party_request_asks_only_missing_gender(utterance, monkeypatch):
    from app.modules.vell import wardrobe
    from app.modules.vell.conversation_schemas import FashionPreferences

    monkeypatch.setattr(
        voice_service, "get_turn_provider", lambda: pytest.fail("Intake must not call an LLM")
    )
    monkeypatch.setattr(
        voice_service, "OpenRouterVoice", lambda: pytest.fail("Intake must not call a cloud LLM")
    )

    response = asyncio.run(voice_service.chat([{"role": "user", "content": utterance}], {}))
    args = json.loads(response["tool_calls"][0]["function"]["arguments"])
    assert args["outfit_category"] == "party"
    row = SimpleNamespace(fashion_preferences={}, version=0)
    monkeypatch.setattr(wardrobe.memory, "snapshot", lambda *_: {})
    result = wardrobe.consult_wardrobe(
        SimpleNamespace(flush=lambda: None), row, FashionPreferences(**args), None, "test"
    )
    assert result["next_question"] == "Should I match outfits for male or female?"
    assert row.fashion_preferences["outfit_category"] == "party"


def test_explicit_ambiguous_correction_is_not_replaced_by_old_party():
    result = asyncio.run(
        voice_service.chat(
            [
                {"role": "user", "content": "An outfit for a small party"},
                {"role": "user", "content": "Actually formal or everyday"},
                {"role": "user", "content": "female"},
            ],
            {"fashion_preferences": {"outfit_category": "all"}},
        )
    )
    assert json.loads(result["tool_calls"][0]["function"]["arguments"])["outfit_category"] == "all"


@pytest.mark.parametrize("text", ["Hello Mira", "Hi!", "Good morning Mira."])
def test_greeting_never_waits_for_cpu_model(text, monkeypatch):
    monkeypatch.setattr(
        voice_service, "get_turn_provider", lambda: pytest.fail("No inference for greetings")
    )
    result = asyncio.run(voice_service.chat([{"role": "user", "content": text}], None))
    assert result["content"].startswith("Hi!")
    assert result["tool_calls"] == []


def test_slow_provider_is_cancelled_within_voice_budget(monkeypatch):
    cancelled = []

    class SlowProvider:
        async def chat(self, *args):
            try:
                await asyncio.sleep(10)
            finally:
                cancelled.append(True)

    monkeypatch.setattr(voice_service, "uses_cloud_chat", lambda: False)
    monkeypatch.setattr(voice_service, "get_turn_provider", SlowProvider)
    monkeypatch.setattr(voice_service, "CHAT_TIMEOUT_SECONDS", 0.01)
    with pytest.raises(AppError) as error:
        asyncio.run(voice_service.chat([{"role": "user", "content": "Explain fabric care"}], None))
    assert error.value.code == "VOICE_CHAT_TIMEOUT"
    assert cancelled == [True]


def test_followups_keep_occasion_and_extract_multiple_facts():
    from app.modules.vell.local_voice import _consultation_arguments

    memory = {"fashion_preferences": {}}
    for text in [
        "could you suggest me an outfit for a party",
        "I want a comfortable outfit",
        "I'm female, 28 years old, 165 cm tall",
        "I am 60 kg",
    ]:
        args = _consultation_arguments(text, memory)
        assert args["outfit_category"] == "party"
        memory["fashion_preferences"].update(args)
    assert memory["fashion_preferences"] == {
        "outfit_category": "party",
        "model_presentation": "FEMALE",
        "age_group": "28",
        "height_cm": 165,
        "weight_kg": 60,
    }


@pytest.mark.parametrize(
    "text, presentation",
    [
        ("male", "MALE"),
        ("Male.", "MALE"),
        ("mail.", "MALE"),
        ("Mail!", "MALE"),
        ("I'm a mail.", "MALE"),
        ("I am mail", "MALE"),
        ("mail please", "MALE"),
        ("female", "FEMALE"),
        ("Female.", "FEMALE"),
    ],
)
def test_gender_answer_advances_to_spoken_age_question(text, presentation, monkeypatch):
    from app.modules.vell import wardrobe
    from app.modules.vell.conversation_schemas import FashionPreferences

    saved = {"outfit_category": "sleep"}
    result = asyncio.run(
        voice_service.chat(
            [{"role": "user", "content": text}],
            {"fashion_preferences": saved},
        )
    )
    call = result["tool_calls"][0]["function"]
    assert call["name"] == "consult_wardrobe"
    args = json.loads(call["arguments"])
    assert args == {"outfit_category": "sleep", "model_presentation": presentation}
    row = SimpleNamespace(fashion_preferences=saved.copy(), version=0)
    monkeypatch.setattr(wardrobe.memory, "snapshot", lambda *_: {})
    monkeypatch.setattr(wardrobe.memory, "studio_for", lambda *_: None)
    output = wardrobe.consult_wardrobe(
        SimpleNamespace(flush=lambda: None),
        row,
        FashionPreferences(**args),
        None,
        "test",
    )
    assert row.fashion_preferences["model_presentation"] == presentation
    assert output["next_question"] == "How old are you, or what age range should I use?"
    from app.modules.vell.local_voice import _tool_result_reply

    assert (
        _tool_result_reply({"role": "tool", "content": json.dumps(output)})
        == output["next_question"]
    )
    assert saved == {"outfit_category": "sleep"}


@pytest.mark.parametrize(
    "text", ["email", "E-mail.", "send mail", "mail me the outfits", "not mail"]
)
def test_gender_homophone_does_not_reinterpret_other_requests(text):
    from app.modules.vell.local_voice import _consultation_arguments

    args = _consultation_arguments(text, {"fashion_preferences": {"outfit_category": "sleep"}})
    assert "model_presentation" not in (args or {})


@pytest.mark.parametrize(
    "saved",
    [
        {},
        {"outfit_category": "all"},
        {"outfit_category": "sleep", "model_presentation": "FEMALE"},
        {"outfit_category": "sleep", "model_presentation": "MALE"},
    ],
)
def test_mail_is_only_resolved_while_gender_is_pending(saved):
    from app.modules.vell.local_voice import _consultation_arguments

    args = _consultation_arguments("mail.", {"fashion_preferences": saved})
    assert (args or {}).get("model_presentation") == saved.get("model_presentation")


def test_measurements_are_collected_without_overwriting_age_or_occasion():
    from app.modules.vell.local_voice import _consultation_arguments

    memory = {
        "fashion_preferences": {
            "outfit_category": "sleep",
            "model_presentation": "FEMALE",
            "age_group": "28",
        }
    }
    for text in ("I am 165 cm tall", "60"):
        args = _consultation_arguments(text, memory)
        memory["fashion_preferences"].update(args)
    assert memory["fashion_preferences"] == {
        "outfit_category": "sleep",
        "model_presentation": "FEMALE",
        "age_group": "28",
        "height_cm": 165,
        "weight_kg": 60,
    }


@pytest.mark.parametrize("tool", ["consult_wardrobe", "update_style_brief"])
@pytest.mark.parametrize(
    "saved", [{}, {"outfit_category": "sleep", "age_group": "28", "model_presentation": "FEMALE"}]
)
def test_provider_cannot_invent_formal_or_overwrite_user_facts(monkeypatch, tool, saved):
    class FabricatingProvider:
        async def chat(self, messages, memory):
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "test",
                        "type": "function",
                        "function": {
                            "name": tool,
                            "arguments": json.dumps(
                                {
                                    "outfit_category": "formal",
                                    "age_group": "40",
                                    "model_presentation": "MALE",
                                }
                            ),
                        },
                    }
                ],
            }

    monkeypatch.setattr(voice_service, "uses_cloud_chat", lambda: False)
    monkeypatch.setattr(voice_service, "get_turn_provider", FabricatingProvider)
    result = asyncio.run(
        voice_service.chat(
            [{"role": "user", "content": "Could you suggest something suitable?"}],
            {"fashion_preferences": saved},
        )
    )
    function = result["tool_calls"][0]["function"]
    assert function["name"] == "consult_wardrobe"
    assert json.loads(function["arguments"]) == saved


@pytest.mark.parametrize(
    "utterance, category",
    [
        ("I am going running", "athletic"),
        ("Something for yoga", "athletic"),
        ("For going to bed", "sleep"),
        ("For shopping", "everyday"),
    ],
)
def test_natural_occasion_does_not_reuse_formal(utterance, category):
    result = asyncio.run(
        voice_service.chat(
            [{"role": "user", "content": utterance}],
            {"fashion_preferences": {"outfit_category": "formal"}},
        )
    )
    assert (
        json.loads(result["tool_calls"][0]["function"]["arguments"])["outfit_category"] == category
    )


def test_unknown_new_occasion_requires_clarification_instead_of_old_formal():
    result = asyncio.run(
        voice_service.chat(
            [{"role": "user", "content": "I want an outfit for a special gathering"}],
            {
                "fashion_preferences": {
                    "outfit_category": "formal",
                    "age_group": "28",
                    "model_presentation": "FEMALE",
                }
            },
        )
    )
    args = json.loads(result["tool_calls"][0]["function"]["arguments"])
    assert args == {"outfit_category": "all", "age_group": "28", "model_presentation": "FEMALE"}


def test_sleeping_request_survives_ambiguous_gender_transcript_and_age():
    memory = {"fashion_preferences": {}}
    for text, category in [
        ("could you suggest me an outfit for sleeping?", "sleep"),
        ("formal.", "sleep"),  # Ambiguous answer to the gender question.
        ("female", "sleep"),
        ("I am 22", "sleep"),
        ("Actually an outfit for formal please", "formal"),
    ]:
        result = asyncio.run(voice_service.chat([{"role": "user", "content": text}], memory))
        args = json.loads(result["tool_calls"][0]["function"]["arguments"])
        assert args["outfit_category"] == category
        memory["fashion_preferences"].update(args)


def test_openrouter_takes_precedence_without_exposing_key(voice_client, monkeypatch):
    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(voice_service.settings, openrouter_api_key="router-only-test"),
    )
    config = voice_client.get("/api/v1/vell/voice/config")
    assert config.json()["data"]["provider"] == "openrouter"
    assert config.json()["data"]["transport"] == "push_to_talk"
    assert "router-only-test" not in config.text
    result = voice_client.post("/api/v1/vell/voice/sessions", json={"sdp": SDP})
    assert result.status_code == 409


def test_ara_speech_adds_a_pause_between_paragraphs():
    def reply(request):
        assert request.url.path.endswith("/audio/speech")
        payload = json.loads(request.content)
        assert payload["voice"] == "ara"
        assert payload["input"] == "Try a linen blazer. [pause] Want to see it on?"
        return httpx.Response(200, headers={"Content-Type": "audio/mpeg"}, content=b"test")

    result = asyncio.run(
        OpenRouterVoice(httpx.MockTransport(reply)).speech(
            "Try a linen blazer.\n\nWant to see it on?"
        )
    )
    assert result["audio"] == "dGVzdA=="


def test_local_pipeline_uses_cloud_chat_when_configured(monkeypatch):
    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(
            settings,
            vell_voice_provider="local",
            vell_local_chat_provider="auto",
            openrouter_api_key="test",
        ),
    )

    class Cloud:
        async def chat(self, messages, memory):
            assert messages[0]["content"] == "How do I care for linen?"
            return {"content": "Try a linen shirt.", "tool_calls": []}

    monkeypatch.setattr(voice_service, "OpenRouterVoice", Cloud)
    assert (
        asyncio.run(
            voice_service.chat(
                [{"role": "user", "content": "How do I care for linen?"}],
                None,
            )
        )["content"]
        == "Try a linen shirt."
    )
    assert voice_service.public_config()["chat_provider"] == "openrouter"


def test_openrouter_key_does_not_override_explicit_local_pipeline(monkeypatch):
    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(
            settings,
            vell_voice_provider="local",
            vell_local_chat_provider="local",
            vell_local_tts_provider="local",
            openrouter_api_key="configured-but-not-selected",
        ),
    )

    assert voice_service.uses_cloud_chat() is False
    assert voice_service.uses_neural_speech() is False
    config = voice_service.public_config()
    assert config["provider"] == "local"
    assert config["chat_provider"] == "ollama"
    assert config["voice"] == "en-us+f3"


def test_local_tool_prompt_is_scoped_to_the_current_intent():
    tools = [
        {"function": {"name": name}}
        for name in ("consult_wardrobe", "get_product_link", "save_outfit")
    ]
    assert _tools_for_turn(tools, [{"role": "user", "content": "Hello Mira"}]) == []
    selected = _tools_for_turn(
        tools,
        [{"role": "user", "content": "I want a formal outfit and a product link"}],
    )
    assert [tool["function"]["name"] for tool in selected] == [
        "consult_wardrobe",
        "get_product_link",
    ]


def test_local_consultation_merges_saved_category_with_new_age_and_presentation():
    result = asyncio.run(
        LocalVoice().chat(
            [{"role": "user", "content": "I am a 35 year old man."}],
            {"fashion_preferences": {"outfit_category": "formal"}},
        )
    )
    assert result["content"] == ""
    assert len(result["tool_calls"]) == 1
    call = result["tool_calls"][0]["function"]
    assert call["name"] == "consult_wardrobe"
    assert json.loads(call["arguments"]) == {
        "outfit_category": "formal",
        "model_presentation": "MALE",
        "age_group": "35",
    }


def test_local_consultation_uses_everyday_request_with_stale_mira_name():
    result = asyncio.run(
        LocalVoice().chat(
            [{"role": "user", "content": "Could you suggest me an outfit for everyday?"}],
            {
                "fashion_preferences": {
                    "model_name": "Mira",
                    "outfit_category": "formal",
                    "age_group": "35",
                }
            },
        )
    )
    call = result["tool_calls"][0]["function"]
    assert call["name"] == "consult_wardrobe"
    assert json.loads(call["arguments"]) == {"outfit_category": "everyday", "age_group": "35"}


@pytest.mark.parametrize("answer,colors", [("Blue", ["blue"]), ("skip", []), ("No preference", [])])
def test_local_color_answer_preserves_required_brief(answer, colors):
    result = asyncio.run(
        LocalVoice().chat(
            [{"role": "user", "content": answer}],
            {
                "fashion_preferences": {
                    "model_presentation": "MALE",
                    "age_group": "35",
                    "outfit_category": "everyday",
                }
            },
        )
    )
    args = json.loads(result["tool_calls"][0]["function"]["arguments"])
    assert args == {
        "model_presentation": "MALE",
        "age_group": "35",
        "outfit_category": "everyday",
        "colors": colors,
    }


@pytest.mark.parametrize(
    "spoken,category",
    [
        ("every day", "everyday"),
        ("gym", "athletic"),
        ("sleepwear", "sleep"),
        ("formal", "formal"),
        ("birthday party", "party"),
        ("streetwear", "street"),
    ],
)
def test_all_chat_providers_route_actual_occasion_before_inference(monkeypatch, spoken, category):
    monkeypatch.setattr(voice_service, "uses_cloud_chat", lambda: True)
    memory = {
        "fashion_preferences": {
            "model_presentation": "MALE",
            "age_group": "28",
            "outfit_category": "formal",
        }
    }
    result = asyncio.run(
        voice_service.chat(
            [{"role": "user", "content": f"Could you suggest an outfit for {spoken}?"}],
            memory,
        )
    )
    args = json.loads(result["tool_calls"][0]["function"]["arguments"])
    assert args["outfit_category"] == category
    # The age answer on the next turn must retain the user's chosen category.
    memory["fashion_preferences"].update(args)
    followup = asyncio.run(
        voice_service.chat(
            [{"role": "user", "content": "I'm 32"}],
            memory,
        )
    )
    assert (
        json.loads(followup["tool_calls"][0]["function"]["arguments"])["outfit_category"]
        == category
    )


def test_local_consultation_replaces_stale_named_model():
    result = asyncio.run(
        LocalVoice().chat(
            [{"role": "user", "content": "35, male."}],
            {"fashion_preferences": {"model_name": "Linh", "outfit_category": "formal"}},
        )
    )
    call = result["tool_calls"][0]["function"]
    assert json.loads(call["arguments"]) == {
        "model_presentation": "MALE",
        "age_group": "35",
        "outfit_category": "formal",
    }


def test_local_consultation_summarizes_verified_tool_result_without_second_inference():
    result = asyncio.run(
        LocalVoice().chat(
            [
                {
                    "role": "tool",
                    "tool_call_id": "test-call",
                    "content": json.dumps(
                        {
                            "status": "recommended",
                            "model_name": "Alex",
                            "outfits": [{"label": "Formal tailoring"}],
                        }
                    ),
                }
            ],
            {},
        )
    )
    assert result == {
        "role": "assistant",
        "content": "I found Formal tailoring for Alex. The first matching look is selected in VELL.",
        "tool_calls": [],
    }


@pytest.mark.parametrize("provider", [LocalVoice, OpenRouterVoice])
def test_voice_uses_grounded_catalog_reply_without_inference(provider):
    recommendation = "This look includes a sage satin dress, which matches your color preference."
    result = asyncio.run(
        provider().chat(
            [
                {
                    "role": "tool",
                    "content": json.dumps(
                        {
                            "status": "recommended",
                            "recommendation_text": recommendation,
                        }
                    ),
                }
            ],
            {},
        )
    )
    assert result["content"] == recommendation
    assert result["tool_calls"] == []


def test_local_chat_timeout_returns_a_clear_api_error(monkeypatch):
    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(
            settings,
            vell_voice_provider="local",
            vell_local_chat_provider="local",
            openrouter_api_key="test",
        ),
    )

    class Slow:
        async def chat(self, messages, memory):
            raise TimeoutError

    monkeypatch.setattr(voice_service, "get_turn_provider", Slow)
    with pytest.raises(AppError) as error:
        asyncio.run(voice_service.chat([{"role": "user", "content": "Explain fabric care"}], None))
    assert error.value.code == "VOICE_CHAT_TIMEOUT"


def test_local_voice_falls_back_if_neural_tts_is_unavailable(monkeypatch):
    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(
            settings,
            vell_voice_provider="local",
            vell_local_tts_provider="auto",
            openrouter_api_key="test",
        ),
    )

    class Cloud:
        async def speech(self, text):
            raise AppError(402, "VOICE_ROUTER_CREDITS", "No credits")

    class Local:
        async def speech(self, text):
            assert text == "Try a linen blazer."
            return {"audio": "local-audio", "mime_type": "audio/wav"}

    monkeypatch.setattr(voice_service, "OpenRouterVoice", Cloud)
    monkeypatch.setattr(voice_service, "get_turn_provider", Local)
    assert asyncio.run(voice_service.synthesize("Try a linen blazer."))["mime_type"] == "audio/wav"


def test_voice_transcription_routes_to_local_service(voice_client, monkeypatch):
    from app.modules.vell import voice_router

    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(voice_service.settings, openrouter_api_key="router-only-test"),
    )
    calls = []

    def local(data, format, *, prompt=None):
        assert "everyday" in prompt and "formal" in prompt
        calls.append(format)
        return {"text": "Please select a male model."}

    monkeypatch.setattr(voice_router, "local_transcribe", local)
    response = voice_client.post(
        "/api/v1/vell/voice/openrouter/transcribe",
        json={"data": "A" * 24, "format": "wav"},
    )
    assert response.status_code == 200
    assert calls == ["wav"]
    assert response.json()["data"]["text"] == "Please select a male model."
    assert (
        voice_client.get("/api/v1/vell/voice/config").json()["data"]["transcription_provider"]
        == "local_faster_whisper"
    )


@pytest.mark.parametrize(
    "preferences, contextual",
    [
        ({"outfit_category": "everyday"}, True),
        ({"outfit_category": "sleep", "model_presentation": "ANDROGYNOUS"}, True),
        ({"outfit_category": "everyday", "model_presentation": "MALE"}, False),
        ({"outfit_category": "everyday", "model_presentation": "FEMALE"}, False),
        ({"outfit_category": "all"}, False),
        ({}, False),
    ],
)
def test_transcription_uses_owned_pending_question(
    voice_client, monkeypatch, preferences, contextual
):
    from app.db.session import get_db
    from app.modules.vell import voice_router

    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(
            voice_service.settings,
            vell_voice_provider="local",
        ),
    )
    conversation_id = "00000000-0000-0000-0000-000000000001"

    def owned(self, session_id, user_id):
        assert str(session_id) == conversation_id
        assert user_id == "voice-test-user"
        return SimpleNamespace(fashion_preferences=preferences)

    monkeypatch.setattr(voice_router.ConversationRepository, "owned", owned)

    def local(data, format, *, prompt=None):
        assert prompt
        if contextual:
            assert "male" in prompt and "female" in prompt
        else:
            assert "everyday" in prompt and "formal" in prompt
        return {"text": "Male."}

    monkeypatch.setattr(voice_router, "local_transcribe", local)
    app.dependency_overrides[get_db] = lambda: None
    try:
        response = voice_client.post(
            "/api/v1/vell/voice/turns/transcribe",
            json={
                "data": "A" * 24,
                "format": "wav",
                "conversation_id": conversation_id,
            },
        )
        assert response.status_code == 200
        assert response.json()["data"]["text"] == "Male."
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_transcription_rejects_unowned_conversation(voice_client, monkeypatch):
    from app.db.session import get_db
    from app.modules.vell import voice_router

    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(
            voice_service.settings,
            vell_voice_provider="local",
        ),
    )

    def owned(*_):
        raise AppError(404, "NOT_FOUND", "Conversation not found")

    monkeypatch.setattr(voice_router.ConversationRepository, "owned", owned)

    def local(*args, **kwargs):
        pytest.fail("Do not transcribe using another user's context")

    monkeypatch.setattr(voice_router, "local_transcribe", local)
    app.dependency_overrides[get_db] = lambda: None
    try:
        response = voice_client.post(
            "/api/v1/vell/voice/turns/transcribe",
            json={
                "data": "A" * 24,
                "format": "wav",
                "conversation_id": "00000000-0000-0000-0000-000000000001",
            },
        )
        assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_openrouter_audio_minimum_is_reported_without_provider_payload():
    transport = httpx.MockTransport(
        lambda _: httpx.Response(
            402,
            json={
                "error": {
                    "message": "This request requires at least $0.50 in balance for audio",
                    "private": "secret",
                }
            },
        )
    )
    with pytest.raises(AppError) as error:
        asyncio.run(OpenRouterVoice(transport).request("audio/transcriptions", {}))
    assert error.value.code == "VOICE_ROUTER_AUDIO_MINIMUM"
    assert "secret" not in error.value.message


@pytest.fixture
def voice_client(monkeypatch):
    monkeypatch.setattr(
        voice_service,
        "settings",
        replace(
            settings,
            openai_api_key="secret-only-test",
            openrouter_api_key="",
            vell_voice_provider="openai",
            vell_voice_enabled=True,
        ),
    )
    voice_service._attempts.clear()
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(id="voice-test-user")

    class Provider:
        async def connect(self, offer):
            assert offer == SDP
            return SDP

    app.dependency_overrides[voice_service.get_provider] = lambda: Provider()
    with TestClient(app) as client:
        token = client.get("/api/v1/auth/csrf").json()["data"]["csrf_token"]
        client.headers.update({"origin": settings.app_origin, "x-csrf-token": token})
        yield client
    app.dependency_overrides.clear()
    voice_service._attempts.clear()


def test_voice_config_and_signaling_keep_keys_private(voice_client):
    config = voice_client.get("/api/v1/vell/voice/config")
    assert config.status_code == 200
    assert config.json()["data"]["configured"] is True
    assert "secret-only-test" not in config.text
    result = voice_client.post("/api/v1/vell/voice/sessions", json={"sdp": SDP})
    assert result.status_code == 200
    assert result.json()["data"] == {"sdp": SDP, "type": "answer"}
    assert result.headers["cache-control"] == "no-store"
    assert voice_client.get("/api/v1/vell/config").status_code == 200
    assert voice_client.get("/health/live").status_code == 200


def test_voice_requires_auth_csrf_and_valid_offer(voice_client):
    assert (
        voice_client.post("/api/v1/vell/voice/sessions", json={"sdp": "invalid"}).status_code == 422
    )
    assert (
        voice_client.post(
            "/api/v1/vell/voice/sessions", json={"sdp": SDP, "model": "override"}
        ).status_code
        == 422
    )
    assert (
        voice_client.post(
            "/api/v1/vell/voice/sessions", json={"sdp": SDP + "m=video 9"}
        ).status_code
        == 422
    )
    assert (
        voice_client.post(
            "/api/v1/vell/voice/sessions", json={"sdp": "v=0" + "x" * 65536}
        ).status_code
        == 422
    )
    assert (
        voice_client.post(
            "/api/v1/vell/voice/sessions", json={"sdp": SDP}, headers={"x-csrf-token": ""}
        ).status_code
        == 403
    )
    assert (
        voice_client.post(
            "/api/v1/vell/voice/sessions",
            json={"sdp": SDP},
            headers={"origin": "https://other.test"},
        ).status_code
        == 403
    )
    del app.dependency_overrides[current_user]
    assert voice_client.post("/api/v1/vell/voice/sessions", json={"sdp": SDP}).status_code == 401


def test_missing_provider_never_returns_success(voice_client, monkeypatch):
    monkeypatch.setattr(
        voice_service, "settings", replace(voice_service.settings, openai_api_key="")
    )
    assert voice_client.get("/api/v1/vell/voice/config").json()["data"]["configured"] is False
    result = voice_client.post("/api/v1/vell/voice/sessions", json={"sdp": SDP})
    assert result.status_code == 503
    assert result.json()["error"]["code"] == "VOICE_NOT_CONFIGURED"


def test_voice_rate_limit(voice_client):
    for _ in range(5):
        assert (
            voice_client.post("/api/v1/vell/voice/sessions", json={"sdp": SDP}).status_code == 200
        )
    assert voice_client.post("/api/v1/vell/voice/sessions", json={"sdp": SDP}).status_code == 429


def test_provider_sets_english_vad_interruption_and_advisor_tools():
    def handle(request):
        assert request.url == "https://api.openai.com/v1/realtime/calls"
        assert request.headers["authorization"] == "Bearer test-key"
        body = request.read().decode()
        for text in [
            '"interrupt_response": true',
            '"semantic_vad"',
            '"language": "en"',
            '"name": "update_style_brief"',
            '"name": "request_try_on"',
            '"noise_reduction"',
            '"type": "realtime"',
        ]:
            assert text in body
        return httpx.Response(201, text=SDP)

    provider = OpenAIRealtimeProvider(
        replace(settings, openai_api_key="test-key"), httpx.MockTransport(handle)
    )
    assert asyncio.run(provider.connect(SDP)) == SDP


@pytest.mark.parametrize(
    "status,body,code",
    [
        (401, "secret", "VOICE_PROVIDER_AUTH"),
        (403, "secret", "VOICE_PROVIDER_AUTH"),
        (429, "quota", "VOICE_PROVIDER_LIMIT"),
        (
            429,
            '{"error":{"type":"insufficient_quota","code":"credit_balance_exhausted","message":"secret"}}',
            "VOICE_PROVIDER_CREDIT_EXHAUSTED",
        ),
        (429, '{"error":{"type":"insufficient_quota"}}', "VOICE_PROVIDER_QUOTA_EXHAUSTED"),
        (429, '{"error":{"code":"rate_limit_exceeded"}}', "VOICE_PROVIDER_RATE_LIMITED"),
        (429, '{"error":[]}', "VOICE_PROVIDER_LIMIT"),
        (500, "secret", "VOICE_INVALID_RESPONSE"),
        (200, "not sdp", "VOICE_INVALID_RESPONSE"),
    ],
)
def test_provider_errors_are_sanitized(status, body, code):
    provider = OpenAIRealtimeProvider(
        settings, httpx.MockTransport(lambda _: httpx.Response(status, text=body))
    )
    with pytest.raises(AppError) as error:
        asyncio.run(provider.connect(SDP))
    assert error.value.code == code
    assert "secret" not in error.value.message


def test_provider_timeout():
    def timeout(_):
        raise httpx.ReadTimeout("secret internal details")

    with pytest.raises(AppError) as error:
        asyncio.run(OpenAIRealtimeProvider(settings, httpx.MockTransport(timeout)).connect(SDP))
    assert error.value.status == 504


@pytest.mark.parametrize(
    "utterance, expected",
    [
        ("Something for coffee", "everyday"),
        ("I want to travel", "everyday"),
        ("An outfit for working out", "athletic"),
        ("For sleeping", "sleep"),
        ("For a night out", "party"),
        ("Streetwear please", "street"),
        ("Not formal, everyday please", "everyday"),
        ("Party instead of formal", "party"),
        ("Formal or party", "all"),
        ("Not formal", "all"),
    ],
)
def test_occasion_corrections_use_positive_user_intent(utterance, expected):
    from app.modules.vell.local_voice import _consultation_arguments

    memory = {
        "fashion_preferences": {
            "outfit_category": "formal",
            "model_presentation": "FEMALE",
            "age_group": "28",
        }
    }
    args = _consultation_arguments(utterance, memory)
    assert args["outfit_category"] == expected
    assert args["model_presentation"] == "FEMALE"
    assert args["age_group"] == "28"
