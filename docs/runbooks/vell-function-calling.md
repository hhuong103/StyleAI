# VELL website Function Calling

## Scope and reused infrastructure

Mira's Realtime provider now receives seven typed website functions. Model output is parsed and validated in the browser, then dispatched through an authenticated FastAPI command endpoint. SQLAlchemy repositories/services retain ownership checks, model identity validation, immutable composition revisions, verified-product eligibility, session versions, explicit image-processing consent and durable job processing. No direct model-generated SQL, arbitrary service lookup, invented product URLs or fabricated inference results are executed.

The pre-existing recommendation implementation was moved from the VELL controller to `domain_service.recommend_outfits`; the old `/vell/recommendations` API keeps its request/response contract. Existing try-on workers and result review are reused. `SavedOutfit` stores outfit selections separately from generated-image `SavedStudioLook` records. Migration `0009` adds only `vell_saved_outfits`; legacy Collection/VELL data is preserved.

## Source files

- Backend: `command_schemas.py`, `command_tools.py`, `command_service.py`, `command_router.py` in `apps/api/app/modules/vell/`.
- Registration/policy/context: VELL `router.py`, `advisor.py`, `voice_service.py`, `conversation_service.py`, `domain_models.py`, `domain_service.py`, `domain_router.py`.
- Migration: `apps/api/migrations/versions/0009_vell_saved_outfits.py`.
- Browser: `voice-command-tools.ts`, `advisor-tools.ts`, `conversation-client.ts`, `useRealtimeVoice.ts`, `command-messages.ts`, `VellAIAssistant.tsx`, `assistant.css`; existing `vell-studio.tsx` renders command changes and the owned library.
- Tests: `apps/api/tests/test_vell_commands.py` and `apps/web/tests/vell-voice.spec.ts`, with existing VELL suites retained.

## API contracts

All JSON responses use the existing `{data,meta:{request_id}}` envelope. All endpoints require cookie JWT authentication. Mutations require configured Origin and CSRF. Command input is a discriminated Pydantic union with unknown fields rejected.

`POST /api/v1/vell/conversations/{sessionId}/commands`

Required header: `Idempotency-Key: <UUID>`. Request example:

```json
{
  "version": 8,
  "studio_version": 4,
  "command": {
    "name": "start_virtual_tryon",
    "arguments": {
      "outfit_index": 3,
      "consent_external_processing": true
    }
  }
}
```

The model tool schema does **not** expose `consent_external_processing`. The browser injects it only from the explicit image-processing checkbox. A model-supplied consent field is rejected by the browser tool schema. The server requires literal true; a model cannot grant the user's consent.

Response example, after actual job acknowledgment:

```json
{
  "data": {
    "command": "start_virtual_tryon",
    "status": "submitted",
    "job_id": "<actual job UUID>",
    "job_status": "QUEUED",
    "generation_complete": false,
    "message": "Job acknowledged. Poll the owned job status; do not claim a generated result merely from submission.",
    "conversation": {"session_id":"<conversation UUID>","version":9,"studio_version":5}
  },
  "meta": {"request_id":"<request UUID>"}
}
```

The conversation field is the full snapshot documented in `vell-conversation-memory.md`; the compact example omits its remaining fields. Commands return HTTP 200 with a business status. The existing direct try-on submission API remains HTTP 202. Errors: 401 login; 403 Origin/CSRF; 404 owned entity/model missing; 409 stale versions, idempotency conflict, preserved garment or inventory invalidation; 422 unknown command/fields, invalid arguments, missing consent, invalid slot/taxonomy; 429 job quota; 503 unconfigured inference provider. Legitimate unavailable/clarification outcomes return explicit business statuses, never success claims.

| Function | Arguments | Behavior and source |
| --- | --- | --- |
| `select_model` | `model_id`, `model_name` and/or `presentation` | Uses registered presets. A generic MALE/FEMALE request selects the first matching registered name deterministically. Changes the studio identity and clears old selection/job bindings. |
| `recommend_outfits` | required `occasion`; optional `style`, `budget_max_vnd`, `preferred_colors` | Uses actual taxonomy and known VND preferences. Missing budget/style asks one clarification. Existing catalog planning/ranking/composition service returns complete eligible outfits, persists their order and selects the first by default. No eligible inventory returns `no_verified_outfits`. No silent FX conversion or fabricated catalog. |
| `start_virtual_tryon` | optional one-based `outfit_index`; consent injected by UI | Resolves current/numbered catalog composition, validates model and stock/URLs through the existing bound-job service, creates or reuses an actual job and returns its ID/status. Different active job blocks switching silently. Illustrative cards return `catalog_selection_required`. |
| `replace_garment` | `slot`; optional `color_code`, preservation/release slots and eligible replacement product/variant IDs | Routes through the existing single-slot conversation service. Missing target color asks a question. Preserves untouched product/variant IDs and creates an immutable revision; it does not create a try-on image. |
| `get_outfit_price` | optional `outfit_index` | Checks each current catalog variant and live attestation expiry, computes stored prices and returns item breakdown/total/currency. Clearly marked `catalog_snapshot`, `live_merchant_price_verified:false`. Illustrative prices are unavailable. |
| `get_product_link` | `slot`, optional `outfit_index` | Returns the selected garment's eligible, admin-attested listing URL. Inactive/unavailable variants or invalid/expired attestations are rejected. No product identity for an illustration returns `verified_link_unavailable`. The UI displays a native HTTPS product link; it does not buy or pay. |
| `save_outfit` | optional `name`, `outfit_index` | Persists owned model + catalog composition or explicitly labeled illustrative reference. Same user/model/reference reuses its saved selection. This is independent of generation completion. |

Indices always resolve against the persisted ordered recommendation list. Tool callbacks never invent IDs. `get_studio_context` exposes actual model/taxonomy options. Legacy contextual/try-on aliases remain compatible but the agent instructions prefer these seven commands.

Additional endpoints:

- `GET /api/v1/vell/conversations/{sessionId}/jobs/{jobId}`: ownership and conversation/job binding required. Returns actual job status, `generation_complete`, `review_status`, `result_ready`, staleness and conversation snapshot. It never starts inference.
- `GET /api/v1/vell/saved-outfits?page=1&page_size=24`: paged owned saved selections.
- `GET /api/v1/vell/saved-outfits/{savedId}`: owned reference, registered model and optional real composition for restore.
- `DELETE /api/v1/vell/saved-outfits/{savedId}`: deletes only that user's selection, HTTP 204; does not delete the underlying model, composition, job or legacy saved image.

## Authorization, concurrency and idempotency

The gateway uses a fixed handler map and typed arguments. All writes flow through authorized VELL services. Requests check both conversation and studio versions. Lock order is User → Conversation → Studio, matching job quota/submission locking. Existing durable `IdempotencyRequest` storage and PostgreSQL advisory locks cache matching responses for 24 hours; changed payload with the same key returns 409. Repeated transport delivery never creates a second composition/job/save. Response replay describes the original acknowledgment; fresh job status must be read separately.

The frontend additionally deduplicates call IDs, executes only completed response outputs and serializes calls. Side-effecting website functions require a detected user turn; try-on is limited to one attempt per user turn. The model cannot choose callback code or grant itself privileges. Failed/cancelled/incomplete model responses do not execute their partial calls.

## Asynchronous job reporting

On submission the browser starts an owned status poll every two seconds while the voice session remains active, with bounded attempts/transient retries. It resumes the current job on reconnect. Job inference continues independently when voice ends or is interrupted; closing voice stops microphone, transport, status polling and pending spoken notifications, not the durable image job.

Terminal status handling checks current selection, bound model asset/hash/version, job/result model and outfit IDs, required views, stored image hash and accessible result files. Changed selections are stale and are not applied as current results. Malformed/missing/tampered results return `invalid_result`. A generated image still awaiting or failing quality review is described accurately; `result_ready` requires APPROVED review. Failures/cancellations are reported as such.

The client sends a trusted service-status message to the existing Realtime conversation only when the user/model is not speaking and no tool/response is busy, then requests a brief spoken update. This update cannot automatically initiate another job. User interruption still uses the existing WebRTC VAD behavior. The UI shows friendly action receipts rather than raw function names and offers manual image-processing consent in the assistant panel as well as the studio.

## Data and deployment limits

The current catalog/URL verification policy still controls eligibility. This change does not add external merchant APIs or claim live stock/price verification. Earlier curated “similar” illustration links are separate from verified catalog identities and are not silently treated as exact purchasable garments. Without eligible real catalog data, recommendation, pricing, links, replacement and inference return their explicit unavailable/clarification states.

Voice provider credentials remain server-only. Automated tests use isolated inventory and mock audio/model events. The test-only image adapter generates fixture bytes, not a certified live inference. A later runtime check found Voice configured, but the live Realtime probe returned HTTP 429 (`VOICE_PROVIDER_LIMIT`), so live English speech, natural interruption and real model function selection are not certified yet. Provider quota/rate access must be restored before manual acceptance.

An explicit optional smoke script is available at `apps/web/scripts/realtime-provider-smoke.cjs`. Run it from `apps/web` with the existing Playwright browser path configured. It uses a synthetic microphone and an English text request, reads the registered public model list and checks whether the live provider requests `select_model`. It does not execute that command, mutate website data, use the real microphone, buy products or generate images. It exchanges SDP through the server's provider adapter without exposing its API key. It may incur a small provider API charge if the provider accepts the call; do not make it part of offline CI. A passing result would verify signaling/function selection, not spoken-input recognition.

Deployment: build API/web/migrate, run migration 0009, update API/web and reload proxy. Existing job workers remain compatible because the job payload/binding contract is reused. No Collection deletion or unrelated module changes are needed.

## Verification record — 2026-11-19

- Migration 0009 applied to the running PostgreSQL instance. `docker compose run --rm --no-deps api alembic check` reports no schema drift. Live health is `ready`; OpenAPI includes the command, owned job-status and saved-outfit endpoints. Public voice config declares all seven functions.
- `docker compose build api web migrate` and the final web rebuild passed. `npm --prefix apps/web run typecheck`, Ruff on changed VELL modules/tests/migration, targeted Prettier and `git diff --check` passed. The global web format check continues to flag the same 25 unrelated files.
- Focused backend command/memory/voice/integration/domain suite: **48 passed**. Command: `docker compose run --rm --no-deps -e APP_ORIGIN=http://localhost:3000 -e GEMINI_API_KEY= api python -m pytest tests/test_vell_commands.py tests/test_vell_conversation.py tests/test_vell_voice.py tests/test_vell_integration.py tests/test_vell_domain.py -q -p no:cacheprovider --tb=short`. Tests use isolated SQLite fixtures, registered test model images and a test-only worker adapter, not merchant inventory or live inference.
- Full backend suite on dedicated PostgreSQL `fashion_test`: **155 passed, two failures** in unchanged non-VELL policy tests (`test_explicit_form_takes_precedence_over_text` and `test_taxonomy_cycle_rule_publish_and_image_validation`). The test environment explicitly sets `APP_ORIGIN=http://localhost:3000`, empties `GEMINI_API_KEY` and points `TEST_DATABASE_URL` to `fashion_test`. No production database is used for the full suite.
- Final `playwright.vell.config.ts` run: **47 passed, one device-specific skip** across desktop/mobile. Includes actual UI callbacks for all seven functions, selecting the third recommendation, manual consent injection, owned saved-library restore, asynchronous completion/pending-review notification, null/optional argument alignment and all previous VELL tests. Provider events and command responses are explicitly mocked. An earlier run found the expanded assistant panel could put Minimize behind Profile; its maximum height was fixed and the final full suite passed.
- The explicit live-provider smoke used only a fake microphone/text request and made no website mutation. It returned `VOICE_PROVIDER_LIMIT` (HTTP 429). This is an external quota/rate block, not a successful live acceptance. No real voice-control success or live generated image is claimed.
