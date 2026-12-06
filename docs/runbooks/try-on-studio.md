# Separate fitting room

Route: `/try-on`. `/vell/fitting-room` redirects here. The main navigation includes Try on. VELL studio is unchanged.

Three illustrative assets live in `apps/web/public/images/try-on/`: navy-puffer.png, orange-shell.png, green-hoodie.png. All are 1086 × 1448 (3:4), RGBA with actual transparency. Generated using the built-in imagegen tool, not the API CLI.

Prompt set: one navy hooded quilted puffer jacket; one burnt-orange technical rain jacket; one forest-green zip-front cotton hoodie. Shared specification: single isolated photorealistic garment, straight frontal orthographic symmetric centered full view, natural proportions, sleeves slightly outward, realistic fabric/seams/pockets/zipper/cuffs/hem, transparent portrait 3:4, no person/mannequin/hanger/accessories/text/logo/watermark/cast shadow/background.

Camera mode requests video only after an explicit click. No audio, uploads, inference calls or persistence. Tracks stop on close and unmount; a late permission grant after unmount is discarded. Users drag the transparent garment and adjust size. This is manual 2D compositing, NOT automatic body-landmark tracking, garment warping, occlusion, or size prediction. These require a separate pose/segmentation implementation. No invented price or retailer relationship is displayed.

Checks: `npm run typecheck`, `npm run build`, `npx playwright test --config playwright.try-on.config.ts`. The browser tests cover selection, downloads, images loading, camera denial, overflow and compatibility redirect on desktop and mobile. Physical camera fit/quality still requires a real webcam check.


## Live AI entry point — 2026-12-06 (supersedes camera mode above)

`Try On Now` opens LiveAIFittingPreview by default. Rack selection and the AI
thumbnail strip share the selected product. Garment changes are serialized on
the existing Decart connection; the UI distinguishes selected and applied items
and offers retry when an image cannot load. AI currently replaces one selected
item per session state, not a validated multi-piece outfit. The local renderer
and independent Snap Lens pilot remain optional modes.

Camera starts only after Open camera. Streaming requires consent, a configured
provider and Vell authentication. The API key is absent in the local root .env;
no paid inference or real-camera quality acceptance was performed.

Activation: sign up at https://platform.decart.ai/, create a key under API Keys,
check Billing and Lucy Virtual Try-On access, and set DECART_API_KEY in root
.env. Set APP_ORIGIN to the browser's exact origin and restart the API with that
environment. Never put the permanent key in NEXT_PUBLIC_* or frontend code.
Open /try-on, select an item, open camera, consent and start Live AI.

Validation: TypeScript; tests/live-ai.spec.ts and tests/ar-dataset.spec.ts via
playwright.rack.config.ts; API tests/test_live_tryon.py. Provider quality still
requires real testing of fabric detail, old clothing replacement, crossed arms,
turning and latency. Test doubles do not establish Anywear-equivalent realism.


## Photo AI default — 2026-12-06

Try On Now now opens PhotoFittingPreview. Select one rack garment, upload a
JPEG/PNG/WebP person photo (8MB / 20MP maximum, minimum side 128px), consent,
and generate. Mobile file capture can open the phone camera where supported.
Desktop supports uploading an existing photo. Compare and PNG download are
available after success. A result keeps the original photo and garment name
from its request even if the rack selection subsequently changes.

Set FASHN_API_KEY in root .env (see https://app.fashn.ai), then recreate the API
with `docker compose up -d --build api` and rebuild web/proxy as appropriate.
The API calls FASHN tryon-max with quality mode, 2k, one PNG, return_base64=true.
Each request costs provider credits; no automatic generation retry is made.
Authentication, CSRF and per-process user rate limits protect generation.
Inputs are validated, EXIF stripped and normalized; person/results are not
persisted by this endpoint. FASHN has its own retention policy. Closing the
page does not cancel an already submitted paid task. Provider errors/timeouts
are explicit; no sample picture is substituted for failed generation.

Tests: TypeScript, Ruff, six API input/configuration/live tests and 21 browser /
lifecycle tests pass. Photo generation tests mock the provider; no account key,
paid call, real generated output or photorealistic acceptance was available.


## Free community prototype — 2026-12-06

Try On Now defaults to FreeFittingPreview. No GPU, commercial API key or Vell
login is required for this mode. The official public demo is
https://huggingface.co/spaces/fashn-ai/fashn-vton-1.5, embedded only after an
explicit click, with a new-tab fallback for login/embedding problems.

Workflow: download the selected garment PNG; open the demo; manually upload
person/garment in its Person Image / Garment Image inputs; select tops, bottoms
or one-pieces and flat-lay; press Try On; download its result; import the image
into Vell for local comparison. Vell cannot synchronize cross-origin inputs,
read the remote queue or retrieve its output automatically. Labels state this.
Users can change the imported result's garment label before import. Uploaded
comparison images are validated locally and remain in page memory.

The demo is a third-party ZeroGPU Space. Login, quotas, queues, availability,
processing and retention are controlled by Hugging Face / the Space owner.
No automated queue retries, shared access tokens or quota bypass are used.
The optional commercial photo mode remains explicitly selected by the user.

Validation: TypeScript and 24 Playwright tests across desktop/tablet/mobile
passed, including opt-in embedding, downloads, image import/comparison/clear,
layout and zero commercial generation/status requests in the free flow.
The iframe test uses a mock; live generation and output realism are unverified.
