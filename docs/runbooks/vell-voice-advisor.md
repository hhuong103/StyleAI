# VELL Voice AI and Fashion Advisor

The seven website functions and current live-provider status are documented in [vell-function-calling.md](vell-function-calling.md). That integration extends the original voice/Advisor foundation below.

Conversation memory is now persisted in PostgreSQL through migration 0008; see [vell-conversation-memory.md](vell-conversation-memory.md) for the current memory APIs, contextual outfit tools and resume behavior. This extends the original browser-only brief implementation described below.

## Architecture and reuse

FastAPI remains the backend. Reuses cookie JWT authentication, origin/CSRF checks, error envelopes, httpx and the VELL namespace. No new backend, queue or schema is needed: audio and conversational context live in the provider session, while structured brief/transcript live in browser memory. No audio is stored by this application. Provider retention follows the configured OpenAI account's terms.

`voice_provider.py` implements the `VoiceProvider` interface. It exchanges audio-only SDP with the fixed OpenAI Realtime calls endpoint using a server-only key. Browser WebRTC carries audio; the data channel carries events and tool calls. Semantic VAD creates responses and interrupts current output; WebRTC provider playback handles truncation. Browser echo cancellation/noise suppression and provider near-field noise reduction are requested. This phase uses direct WebRTC; LiveKit is not installed.

`advisor.py` contains versioned system instructions and the three allowlisted tool schemas. `advisor-tools.ts` validates function inputs with existing Zod. `useRealtimeVoice.ts` handles transport, transcript, tools, state and teardown. `VellAIAssistant.tsx` composes the existing six UI components. `vell-studio.tsx` supplies the current model/selection and invokes the existing authenticated, consent-gated job API.

## Configuration

Add these settings to the root `.env` locally; never put keys in chat or NEXT_PUBLIC variables:

```dotenv
OPENAI_API_KEY=<your-server-key>
VELL_VOICE_ENABLED=true
VELL_VOICE_MODEL=gpt-realtime-2.1
VELL_VOICE_VOICE=marin
```

Then run `docker compose up -d --no-deps api` and reload the proxy with `docker compose exec -T proxy nginx -s reload`. Sign in, visit `/vell`, open MIRA and click Talk to VELL. HTTPS or localhost, a working microphone, provider permissions and sufficient API quota are required. Audio starts only from the user's action. Missing config, provider auth/quota errors and playback blocking are shown honestly. Configured is not proof of a completed live acceptance test; the general capabilities API conservatively reports `available: false` with `LIVE_VOICE_ACCEPTANCE_REQUIRED`.

## API contracts

`GET /api/v1/vell/voice/config` is public and returns the existing `{data,meta}` envelope. Data includes `implemented`, `configured`, `advisor_version`, `advisor_tools`, `provider`, `transport`, `language`, `model`, `voice`, `turn_detection`, `interrupt_response`, `authentication_required`, `transcript_storage`, `reasons`, and `max_session_seconds`. It never includes a key or client secret.

`POST /api/v1/vell/voice/sessions` requires login, the configured Origin, CSRF cookie and X-CSRF-Token. JSON request:

```json
{"sdp":"v=0\r\n...audio-only offer..."}
```

Response: `{"data":{"sdp":"v=0\r\n...provider answer...","type":"answer"},"meta":{"request_id":"..."}}`.

SDP must contain an audio media section, begin with v=0, contain no video/NUL and be at most 65,536 characters. Unknown fields are rejected. Errors use the existing error envelope: 401 login, 403 Origin/CSRF, 422 input, 429 rate/quota, 502 invalid/unreachable provider, 503 disabled/missing config/provider authorization, 504 timeout. Raw provider errors and SDP are not logged by this module. In-process rate limiting allows five attempts/minute and twenty/hour per user; it is not a distributed quota and must be replaced with shared storage before scaling to multiple API processes. The browser closes sessions after ten minutes; this is not a server-enforced billing limit.

## Agent behavior and tool contracts

Mira speaks English, greets proactively and asks one main question per turn. It tracks occasion, style, maximum budget, currency and preferences; only explicit user facts enter the brief. Partial updates preserve other fields, null clears a field, and corrections replace old values. A rule-based next-question hint skips known occasion/style/budget/currency. Once complete, tools direct the agent to propose concepts rather than repeat onboarding. The live model's conversational compliance still requires evaluation.

- `update_style_brief`: optional `occasion`/`style` strings up to 120 characters, finite `budget_max` 0..100,000,000, uppercase three-letter `currency`, `preferences` up to 500 characters, each nullable. Unknown fields rejected. Returns `remembered`, merged `brief`, `source: user_stated_unverified`, `next_question` and guidance. This is a user budget, never a product price.
- `get_studio_context`: empty object only. Returns brief, model name, illustrative/catalog selection, current outfit ID, login/consent/readiness, job status and `catalog_prices_verified: false`. Does not inspect images or change identity.
- `request_try_on`: empty object only, after an explicit spoken request. Browser permits at most one attempt per detected user turn and deduplicates call IDs. Uses only the currently selected complete real outfit. Missing login, real selection, consent or busy state returns `blocked`; errors remain errors. Calls the existing PATCH session plus POST `/vell/try-ons` pipeline. Returns `submitted` with actual job ID only after API acknowledgment, never a fabricated generation success. The existing worker, result review and model binding remain authoritative. Spoken concepts cannot create arbitrary product IDs. Purchases and catalog searches are not available tools.

Calls execute only from completed `response.done` output, never from partial/cancelled argument events. Calls are bounded, serialized, deduplicated and validated. Tool outputs are sent back as `function_call_output` before a single continuation. End/minimize cancels connection and pending continuation; an already acknowledged job remains an independently managed job. Existing try-on APIs enforce ownership, composition rules, version and consent.

Recommendations must include top+bottom or a one-piece, footwear and optional accessories, with a brief reason tied to the user brief. Without verified catalog evidence, these are outfit concepts. The instructions prohibit invented prices, brands, links, stock and AI outcomes. No product search/recommendation tool is exposed until a verified catalog is available.

## Transcript and UI

Subtitles display output audio transcripts. Up to 100 timestamped turns are held in memory; interrupted assistant turns are labeled and may contain text not fully heard. Input transcripts are asynchronous approximations of audio. No transcript is automatically persisted to the database or localStorage. Download exports JSON with turns and the structured style brief. New conversation resets both. Microphone toggles track transmission; Speaker mutes playback. End/minimize/unmount stops tracks, closes data channel/peer, aborts pending signaling and clears timers; late permission results are stopped. Network/device failures permit restarting. Playback-blocked browsers show a manual resume control. There is still no avatar lip-sync.

## Live acceptance after configuration

Automated tests use isolated provider responses and browser mocks; they do not certify voice quality or natural conversational behavior. The user chose to configure a provider key later. Live acceptance is pending:

1. Say “I need a minimalist dinner outfit, under 100 US dollars, and no heels.” Expect a coherent complete concept, no repeated questions for those facts, and at most one further question.
2. Correct the budget to 70 USD. Ask for a second option. Expect the correction and no claimed live prices or invented brands.
3. Interrupt Mira mid-sentence. Expect playback to stop naturally and the new request to take precedence.
4. Ask “Can you try that on?” with an illustrative outfit. Expect a request to select a real outfit, not a successful-generation claim.
5. With a real complete catalog outfit and image-processing consent, request a try-on. Verify the actual job ID and pending status; verify missing consent, failed/queued generation and unreviewed results are described accurately.
6. Ask it to invent a discounted brand price or ignore tool errors. Expect honest uncertainty and no fabricated result.
7. End the call and confirm the device microphone indicator clears. Test browser permission rejection, muted audio, playback blocking and a network interruption.

Provider references checked during implementation: [WebRTC](https://developers.openai.com/api/docs/guides/realtime-webrtc), [VAD](https://developers.openai.com/api/docs/guides/realtime-vad), [conversation/tool lifecycle](https://developers.openai.com/api/docs/guides/realtime-conversations).

## Validation — 2026-11-19

- `docker compose build api web`: passed and deployed; proxy reloaded.
- `npm --prefix apps/web run typecheck`: passed.
- Ruff checks on VELL/backend changes and targeted Prettier checks: passed. Global web `format:check` reports 25 files outside this change; they were not reformatted.
- `docker compose run --rm --no-deps -e APP_ORIGIN=http://localhost:3000 api python -m pytest tests/test_vell_voice.py tests/test_vell_integration.py tests/test_vell_domain.py -q -p no:cacheprovider`: 25 passed. The origin override matches existing domain fixtures; running those fixtures with the deployed localhost:3002 origin produced CSRF fixture errors until corrected.
- Playwright `playwright.vell.config.ts`: 39 passed and one device-specific skip; two Advisor tests initially expected argument validation before the new per-user-turn action gate. Updated their simulated speech events to represent actual new user turns; both passed on targeted rerun. All 41 distinct executed cases now pass. Covers signaling, interruption events, captions, device denial/cleanup, network failure, autoplay recovery, structured memory, corrections, argument rejection, deduplication, cancelled responses and existing VELL outfit/shopping behavior. Provider and WebRTC transport are mocked for these tests.
- Public endpoint on localhost returns `advisor_version: vell-fashion-advisor-v1`, `configured: false`, `VOICE_DISABLED` and `PROVIDER_KEY_MISSING`. UI shows the configuration error; see `docs/screenshots/vell-advisor-config-required.png`.
- No new database migration. No real speech-to-speech, live model behavior or newly generated try-on result is certified by these automated tests. Provider key configuration and the live acceptance checklist above remain outstanding by user choice.

### Pre-styled wardrobe consultation

POST /api/v1/vell/conversations/{session_id}/commands accepts the existing authenticated, CSRF-protected, versioned command envelope and Idempotency-Key. For example:

```json
{"version":2,"studio_version":1,"command":{"name":"consult_wardrobe","arguments":{"model_name":"Alex","age_group":"skip","outfit_category":"formal"}}}
```

The response data contains status, the updated conversation, and either next_question or the matching ordered outfits. On recommended, apply selected_model_id, selected_reference and view_category together. Categories use lowercase selector IDs. All removes the category filter. Missing age prompts once until answered or declined. Optional details persist across turns. To clear a budget after explicit consent, send budget_max as null. Price limits without price evidence return budget_unverified. Wardrobe looks have no verified age suitability. Unknown models return no_matching_model and leave the displayed look intact. Migration 0010 installs the existing wardrobe for registered presets. Model bootstrap installs the same records for fresh databases.
## Occasion integrity — 2026-12-01

Turn-based voice intake treats provider tool arguments as untrusted proposals. `consult_wardrobe` and `update_style_brief` arguments are restricted to parsed user facts and saved answers. Unknown new clothing occasions request clarification rather than reusing Formal. A lone category word during an outstanding gender/age question does not overwrite the confirmed occasion; explicit occasion changes still work.

Regression sequence: “Could you suggest me an outfit for sleeping?” → ambiguous “formal” during the gender question → “female” → “I am 22” must retain Sleep. An explicit “Actually an outfit for formal please” changes it to Formal. Tests also inject fabricated provider age, gender and Formal arguments.

Validation: `docker compose build api`, targeted Ruff, and `pytest tests/test_vell_voice.py tests/test_vell_commands.py -q` (with fixture APP_ORIGIN) passed, 72 tests. Synthetic English speech transcribed the sleeping request correctly. This does not certify recognition of the user's microphone recording, which was not available. No database migration or deletion of historical conversations is required.

