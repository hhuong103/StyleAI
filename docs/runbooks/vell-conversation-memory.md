# VELL conversation memory

## Implementation and dependencies

Reuses FastAPI authentication/CSRF/error envelopes, SQLAlchemy, PostgreSQL JSONB, existing model presets, `vell_sessions`, immutable compositions and bound try-on jobs. Migration `0008` adds only `vell_conversations`. Collection data is untouched. Redis is not required for this phase; PostgreSQL is the source of truth. The active Realtime connection and audio buffers stay transient.

Files: `conversation_schemas.py`, `conversation_repository.py`, `conversation_service.py`, `conversation_router.py` under `apps/api/app/modules/vell/`; model in `domain_models.py`; migration `0008_vell_conversation_memory.py`. Frontend uses `conversation-client.ts`, the Advisor tools, Voice hook and existing VELL studio bridge.

Persisted data:

| Requested field | API/source |
| --- | --- |
| sessionId | `session_id`: conversation UUID |
| selectedModelId | `selected_model_id`: authoritative linked studio model |
| fashionPreferences | `fashion_preferences`: occasion, style, colors, budget, currency, preferences and explicitly stated model presentation |
| recommendedOutfitIds | `recommended_outfit_ids` and ordered `recommended_outfits` with source |
| selectedOutfitId | `selected_outfit_id` and `selected_reference` |
| conversationState | `conversation_state`: preserved slots/garment IDs, pending edit, last revision and displayed category |
| currentTryOnJobId | `current_try_on_job_id`: authoritative `vell_sessions.active_job_id` |

`studio_session_id`, `studio_version`, `version`, actual selected model presentation, selected garment IDs and color taxonomy are also returned. Job IDs are not writable from an AI tool or client patch. Catalog references must belong to the authenticated user; illustrative IDs must belong to the supported preset. An illustrative ID is explicitly labeled and never represented as a real catalog composition.

## API contract

All responses use `{data,meta:{request_id}}`. All endpoints require login. Mutations require configured Origin and CSRF. Errors: 401 auth, 403 CSRF/Origin, 404 ownership/not found, 409 stale version or selection/preservation conflict, 422 validation/reference/color/slot errors. Foreign users receive 404. Input schemas reject unknown fields and bound list/string lengths.

- `POST /api/v1/vell/conversations` — `{ "model_id": "<preset UUID>" }`, returns 201 with memory snapshot and creates a linked studio session.
- `GET /api/v1/vell/conversations/{sessionId}` — read snapshot.
- `PATCH /api/v1/vell/conversations/{sessionId}` — requires `version`. Optional `studio_version` additionally guards external studio changes; the web client always sends both. Supports partial `fashion_preferences`, `model_id`, ordered `recommended_outfits`, `selected_reference`, `view_category`.
- `POST /api/v1/vell/conversations/{sessionId}/actions` — requires `version`, supports `studio_version` and actions below.

Example patch (use actual owned IDs and versions returned by the API):

```json
{
  "version": 2,
  "studio_version": 2,
  "fashion_preferences": {
    "occasion": "date",
    "style": "Korean",
    "colors": ["white", "beige"],
    "budget_max": 1500000,
    "currency": "VND"
  },
  "recommended_outfits": [
    {"id": "<owned outfit 01 UUID>", "source": "catalog"},
    {"id": "<owned outfit 02 UUID>", "source": "catalog"}
  ],
  "selected_reference": {"id": "<owned outfit 02 UUID>", "source": "catalog"}
}
```

Preference updates merge provided fields; omitted fields survive and null clears a preference. Changing the model clears outfit references, preservation constraints and the active job while retaining stated fashion preferences. A model's presentation is returned separately from user-stated preferences, so the agent must not infer a user's identity from an avatar.

## Contextual actions

- `resolve_reference`, optional `outfit_index`: resolves the current selection, or a **one-based** index into the persisted ordered list. Returns `resolved` and the actual reference. Out-of-range is rejected; no arbitrary fallback.
- `select_outfit`, optional `outfit_index`: selects the resolved reference, updates the studio and clears its old active job. Returns `selected`.
- `keep_garments`, `keep_slots`/`release_slots`: adds preservation constraints. Previously preserved slots remain unless explicitly released. Catalog constraints retain the exact product/variant IDs. Release is only appropriate after an explicit user request.
- `edit_garment`, `slot`, `color_code`, optional `keep_slots`/`release_slots`, optional replacement product+variant IDs: edits only the selected garment. If an ordinal points elsewhere, select it first. Ambiguous “shirt” with inner top and outerwear requires the agent to ask which one. Taxonomy color codes come from the snapshot; unknown colors are rejected.

Example “change the trousers to black but keep the top and shoes”:

```json
{
  "version": 4,
  "studio_version": 3,
  "action": "edit_garment",
  "slot": "BOTTOM",
  "color_code": "BLACK",
  "keep_slots": ["INNER_TOP", "SHOES"]
}
```

Only eligible real products of the same category, requested color, appropriate model presentation and same selected size are considered. Variants must be active/available and URL attestations must still be valid. VND budget limits include all unchanged garments; other currencies are not silently converted. Search is bounded. One eligible variant can be selected; multiple variants return `clarification_required` with up to twelve candidates; no eligible variant returns `no_verified_match`. The pending edit is saved without changing the selected outfit. Replacement IDs are accepted only if they occur in the eligible set.

On success `outfit_revised` returns a new immutable composition, advances selection to that revision and replaces its reference in the ordered list. Every untouched slot retains exactly the same product and variant IDs. The original outfit remains intact. The old active job is cleared. This is a metadata revision, not an AI image generation success; an explicit try-on request still uses the existing consent-gated pipeline.

Illustrative outfits return `catalog_selection_required`, retain the requested target/preservation plan and do not change images or invent purchasable garments. This enables contextual understanding even when verified catalog inventory is unavailable.

## Frontend and agent integration

The browser retains only an opaque conversation pointer per signed-in user/model in sessionStorage. Talk to VELL restores that conversation, its style brief and selected outfit/category before opening Realtime. The backend injects the owned memory snapshot into provider instructions as data; the greeting skips known questions. `contextual_outfit_action` is an allowlisted, validated tool. New model names/IDs cannot be guessed by the model.

The agent uses `remember_outfit_recommendations({outfits:[{id,source},...]})` before presenting numbered selectable recommendations. These references are validated by the backend and retained in spoken order with `recommendation_source: advisor`. Ordinary view synchronization does not overwrite that order; changing the model/category starts a new displayed reference list. Purely conceptual recommendations use an empty reference list, so “the second outfit” cannot silently select an unrelated card. Until the agent registers a spoken list, the displayed outfit order is used.

Manual studio changes during an active voice session are debounced and synchronized; tool calls synchronize first. Writes are serialized. End attempts to flush the current view. A successful try-on binds to the same studio session, so job tracking uses the authoritative backend pointer. Closing the tab abruptly may lose the last debounce interval; prior acknowledged writes survive. Only compact structured state is persisted in this phase; raw audio and full transcripts remain unrecorded by VELL.

Concurrent writes lock the conversation row and check `version`; the web client additionally checks `studio_version`. On conflict, the client refreshes but does not replay old actions or overwrite the newer state. It blocks subsequent writes until the voice session is reopened. No Redis or distributed cache invalidation is involved.

The sessionStorage pointer survives page reload/reconnection in the same tab, not a cleared browser session. Backend records remain addressable by their owned UUID. There is no cross-device conversation picker or automatic long-term personal memory yet.

## Validation and live acceptance

Automated tests cover ordered references, partial preference updates, persistence across requests, ownership isolation, validation, stale versions, immutable one-slot revisions, exact preservation, no-match/illustrative behavior and memory injection into Realtime. A dedicated PostgreSQL test exercises two simultaneous writers with row locking. Browser tests cover pointer restoration after reload and a contextual illustrative edit without a fabricated visual change.

After configuring a real Voice provider, say the occasion/style/budget, select “the second outfit”, then ask to change only the trousers while keeping the top/shoes. Check tool outputs against actual IDs. Reconnect and verify that known facts and selection are restored. With illustrative inventory, expect an honest catalog-selection request; with eligible verified variants, expect an actual composition revision. Live speech interpretation remains pending until provider configuration and manual acceptance.

## Verification record — 2026-11-19

- Migration `0008` applied successfully on the running PostgreSQL database. `docker compose run --rm --no-deps api alembic check` reports no schema drift. Live VELL health is ready and `conversation_memory` capability is implemented/configured/available with authentication required.
- `docker compose build api web migrate`, web typecheck, Ruff for changed backend modules/tests, targeted Prettier and `git diff --check` passed. The global web format check still reports 25 files outside this change; they were not reformatted.
- Targeted backend verification: **38 passed**, including a real PostgreSQL concurrent-writer test on the dedicated `fashion_test` database. Command: `pytest tests/test_vell_conversation.py tests/test_vell_conversation_postgres.py tests/test_vell_voice.py tests/test_vell_integration.py tests/test_vell_domain.py tests/test_api.py::test_virtual_try_on_reports_missing_provider_configuration -q -p no:cacheprovider`, run in the API container with `APP_ORIGIN=http://localhost:3000`, empty `GEMINI_API_KEY`, and `TEST_DATABASE_URL` pointed to `fashion_test`.
- Full backend suite with that test environment: 142 passed and two failures in unchanged non-VELL policy tests: `test_explicit_form_takes_precedence_over_text` expects no budget warning despite conflicting text/form budgets; `test_taxonomy_cycle_rule_publish_and_image_validation` expects publication but receives 409. These modules/tests were not modified in this task. An earlier full run inherited a configured Gemini key and also failed the missing-provider test; explicitly emptying the key corrected that environment-dependent case.
- Full VELL Playwright suite: **43 passed, one device-specific skip**. The subsequent spoken-recommendation ordering refinement was rechecked in the 18-case Voice/Advisor/Memory desktop+mobile subset. Browser/provider mocks are used for speech tests, while backend persistence/ownership/revision tests use actual database sessions.
- No live provider inference or new generated try-on image is claimed. The user's provider-key setup remains deferred.
