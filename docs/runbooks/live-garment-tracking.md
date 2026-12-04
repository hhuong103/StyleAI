# Local 2D garment tracking (optional mode)

The optional local 2D camera renderer uses MediaPipe Pose Landmarker Lite, bundled locally under
`public/models/pose` with matching WASM from `@mediapipe/tasks-vision` 0.10.32.
Video frames remain in the browser. No generated-image service is called.

`pose-fit.ts` maps source shoulders and hem to video shoulders/hips. The upper
garment renderer in `garment-mesh.ts` tessellates the source PNG, keeps its torso
anchored, and bends sleeves through shoulder, elbow and wrist positions.
T-shirt cuffs end along the upper arm. Missing arm landmarks no longer hide the
whole garment: that side uses the torso-aligned source sleeve. Missing torso
landmarks still hide the garment. All geometry uses unmirrored video pixels; only the
final canvas is mirrored. Smoothed pose coordinates reduce jitter.

Face and hair are restored using the bundled Selfie Multiclass semantic model.
Palms use body-skin class pixels in a wrist-local region. Labels are checked from
model metadata. This is semantic compositing, not accurate depth occlusion.
Crossed arms, side views and hidden joints remain challenging. The old clothing
is not erased, so its exposed parts remain visible. There is no cloth simulation,
dynamic fabric shading or photorealistic replacement guarantee.

Verification: TypeScript/build; synthetic pose test confirms a bent arm moves
the cuff while torso remains fixed, finite geometry and low-confidence hiding;
browser test loads the actual model on a blank camera stream. These checks do
not establish fidelity on a real person's movements. Physical camera acceptance
requires front-facing tests with both arms visible: lower/raise each arm, bend
each elbow, translate/lean, cross arms, leave/re-enter the frame and change tops.

Regression findings (2026-12-02): requiring confidence > .65 for all eight arm
and torso points incorrectly hid garments on stationary people with occluded
wrists. The new test explicitly lowers all arm confidences while retaining a
valid torso. An actual still-person camera fixture also exercises both models.
Visual inspection exposed antialiased triangle-clip cracks; clips now overlap
by a 0.7px fringe while texture transforms remain unchanged. The still-person
result demonstrates detection and removes the wire-grid artifact, but visibly
retains the person's original long sleeves beneath a short-sleeve virtual tee.
This is direct evidence that photorealistic clothing replacement is NOT solved.
# Live AI integration — 2026-12-02

The default Try On Now experience now opens **Live AI**, using Decart Lucy
V-TON 3.6 through the official `@decartai/sdk` 0.2.14. It sends the selected
garment reference and a live camera stream, and displays the returned video.
The existing MediaPipe/PNG renderer remains explicitly labelled **local 2D**.
It is not the generative renderer and still cannot remove the original clothes.

## Enable live video generation

1. Create a Decart account at https://platform.decart.ai/ and enable access/credits
   for Lucy V-TON. Check the provider's current pricing before running a session.
2. Put `DECART_API_KEY=...` in the root `.env`, never in chat or `NEXT_PUBLIC_*`.
   Set `APP_ORIGIN` to the exact browser origin (currently `http://localhost:3002`).
3. Run `docker compose up -d --no-deps api` to recreate API with the new environment.
4. Sign into Vell. Open `/try-on`, choose a garment and select Try On Now.
   Open camera, review the original video, accept the Decart processing notice,
   then select **Bắt đầu Live AI**.
5. Compare AI and original views. Choose another thumbnail to update the same
   session; Stop, close, pagehide and hidden tab release camera and connection.

The status endpoint only checks whether a key is configured, not whether the
account has credits or model permissions. No permanent key reaches the browser.
The token endpoint requires Vell authentication and existing Origin/CSRF checks.
Tokens are model/origin-scoped, expire after 60 seconds for new connections, and
limit a session to 120 seconds. Issuance is limited to 5/minute and 20/hour/user
within each API process. A distributed quota/billing system is still needed for
multi-replica public commercial deployment.

No paid provider calls or camera uploads were performed during implementation:
the owner has no Decart key yet. Lifecycle/API tests use test doubles and cannot
establish visual realism, latency, clothing fidelity or production WebRTC
reachability. Acceptance with an enabled account must cover stationary arms-down,
arm crossing, turning, changing shirt/jacket/trousers/dress, hair/hands occlusion,
old clothing replacement, mobile bandwidth, disconnect and provider credit errors.
Do not claim photorealistic acceptance until those checks pass on actual output.

SDK connect does not expose cancellation while its promise is pending. Stop
immediately ends local tracks and aborts credential requests, and disconnects
any late connection handle. The server-side duration constraint bounds a session
if browser cleanup fails. The UI timer measures elapsed connection time, not the
provider's billing meter. A token's expiry alone does not stop an active session.

Primary references:
- https://github.com/DecartAI/tryon-examples
- https://docs.platform.decart.ai/getting-started/client-tokens
- https://docs.platform.decart.ai/sdks/javascript-realtime

Files added: `live-ai-fitting-preview.tsx`, `live-ai-session.ts`, `decart-live.ts`,
`live_tryon_router.py`, `live-ai.spec.ts`, `test_live_tryon.py`.
Files updated: fitting-room component/styles, API config/router, Compose and env
example, package manifests, OpenAPI/generated types, rack test configuration and
local-pose tests. No catalog or seed changes are required by this integration.

Validation: production Docker build and deployment at localhost:3002 succeeded;
33 rack/lifecycle/browser checks passed across desktop, tablet and mobile;
4 API tests passed (unconfigured service, authentication, scoped credential
payload and issuance/consent limits). TypeScript, Ruff and diff whitespace checks
passed. Browser screenshots reviewed in `apps/web/test-results/live-ai-*.png`.
The deployed status correctly reports `configured: false` until a key is added.



## Snap migration: current default

The rack opens SnapFittingPreview. Decart code remains unused by this flow.
Runtime configuration: SNAP_CAMERA_KIT_WEB_TOKEN, SNAP_TRYON_LENS_ID,
SNAP_LENS_GROUP_ID in root .env. Use a browser SDK token, never a private Snap
API key. Configure allowed origins in Snap. Recreate web after setting values:
`docker compose up -d --no-deps web`.

No Snap account, published Lens or 3D garment asset was supplied. Real garment
fit, sleeve deformation and occlusion remain UNVERIFIED. The selected rack PNG
is not automatically the garment in the Lens; the pilot UI states this.

Prepare one Lens in Lens Studio using the official Cloth Simulation Try-On
hoodie/coat example. Keep 3D Body Tracking, cloth constraints, body colliders and
Full Body Occluder. Check sample asset licensing before redistribution. Preview
arms-down, elbow bending, crossed hands, torso rotation, leaving/reentering frame,
and original clothing exposure. Publish through the owner's Snap account and
add it to a Camera Kit Lens Group. Configure its IDs and test actual Web output
on desktop/mobile before adding garments. No published Lens was created here.

https://developers.snap.com/camera-kit/integrate-sdk/web/web-configuration
https://developers.snap.com/lens-studio/features/try-on/cloth-simulation-try-on


## Current default: local MediaPipe pipeline

The default mode is again LiveFittingPreview, using bundled Pose Landmarker Lite,
Selfie Multiclass, torso alignment, piecewise sleeve mesh and Canvas 2D triangle
rendering. No provider credentials are required. Snap remains optional.

PoseSmoother uses One Euro adaptive low-pass filtering (1.2 Hz minimum cutoff,
normalized-coordinate speed beta 8, derivative cutoff 1 Hz). It resets after
tracking loss, gaps over 250 ms or low-confidence joint reacquisition. Applying
EMA, One Euro and Kalman in sequence would add delay, so only One Euro is used.
Skin near reliable forearm segments crossing the torso is now restored through
the semantic mask, in addition to hands, face and hair. It does not recover
sleeved forearms or provide true depth ordering. Canvas 2D remains the renderer;
no 3D garment or physical cloth simulation was introduced in this change.

The short-sleeve asset may expose the original long sleeves. This approach does
not erase original clothes or synthesize unseen fabric. Real camera movement
and photorealistic acceptance remain separate from deterministic geometry tests.


## Raised-arm regression

Sleeve deformation previously clamped its longitudinal coordinate at the cuff
but retained full influence on source pixels below it, including the lower side
and hem. Raising arms pulled those vertices toward the arm, forming triangular
stretched torso panels. Sleeve influence now fades out at the source cuff.
Regression uses the tee anchors and both arms above shoulders: all vertices at
source y >= 0.5 retain the original torso mapping. Three geometry regressions
pass. This fixes that source of stretching, not photorealistic replacement:
source PNG still lacks back/side geometry, dynamic folds and old-clothes removal.
Physical raised-arm output must be checked separately from numeric mesh tests.


## Parametric 3D prototype

Local rendering now uses Cloth3D (Three.js). Procedural elliptical shells form
shirt torso/sleeves, trouser legs and dress. Verlet integration, edge-distance
constraints and radial body collision are applied per frame. Top rings are
pinned. Semantic hair/face/skin compositing remains active. No external key.

Limitations: generic solid-color geometry rather than faithful garment assets;
parts not stitched into a production clothing pattern; no self-collision,
full inter-limb collision or calibrated sizing. Collision bodies are approximate.
No original clothing removal. It is a technical prototype, not photorealistic
acceptance. Need tailored neck/armhole/crotch topology, UV/PBR assets, calibrated
body depth and actual webcam validation before release as realistic try-on.

## Camera-first selection flow

The camera can open with an empty outfit. An outline guides framing until a
garment can render; selecting a rack item while the camera is open applies it.
The centered rack item also applies directly in this mode; View Details remains
available separately. Clearing the outfit returns to the camera and guide.

This flow does not establish Anywear-level visual quality. The current renderer
still has the prototype limitations above and cannot reconstruct the selected
product's texture, tailoring or remove the original clothing. The two reference
images describe both a workflow and a visual-quality requirement; only the
workflow is addressed by this change.

## Connected tee pilot (replaces tubes for ar-v1-tshirt only)

`pilot-shirt-pattern.ts` builds an original front/back sewing-pattern mesh;
shoulder, side and underarm boundaries are welded. Neck, both cuffs and hem
remain open. There are 3,982 vertices and 7,680 triangles. The topology test
checks one connected surface, manifold edges and exactly four boundary loops.
`scripts/export-pilot-shirt.mjs` exports the same source as
`public/models/garments/vell-pilot-tee.glb` for external inspection.

`pilot-shirt.ts` fits this mesh to a shoulder/hip frame with depth and upper-arm
frames, distance constraints, pinned shoulder/collar vertices, a torso ellipse
and upper-arm capsule collision. It bounds large solver excursions and resets
on tracking gaps/scale jumps. The fabric bump is procedural; it is not a texture
reconstruction of the product PNG. The existing semantic foreground compositing
still applies. Other garments retain the previous tube prototypes.

The render camera now has a conventional projection; a scene reflection maps
video Y-down coordinates. This lets Three account for the winding reflection
in the world transform instead of inverting the projection unnoticed.

Acceptance remains limited: numeric standing/arms-up/yaw tests and a stationary
camera fixture verify stability, not photorealism. Actual webcam motion, layered
garments, self-collision, occluded elbows, body size calibration and removing the
original clothes are not solved. Do not advertise this as Anywear-equivalent.


## Tracking and deformation corrections (2026-12-03)

Current local renderer: Cloth3D/PilotShirt, not the earlier Canvas mesh.
PilotShirt acquires from shoulders/hips at confidence 0.5 and retains an existing
track down to 0.35. Missing/invalid elbows use body-relative resting sleeves;
wrists never gate the torso. Missing whole poses clear simulation history.
Invalid/out-of-frame torso coordinates hide the mesh. One Euro filters x/y/z
and resets invalid joints. UI detection is independent of garment render count.

Sleeve influence excludes the lower torso. Rest edge lengths come from the
canonical pattern scaled to the body, not the initial arm pose. Sleeves rotate
in physical pattern coordinates without being compressed to a fraction of the
observed upper arm. The torso basis is orthogonalized and simulation uses bounded
substeps up to 1/60 second. Lower torso excursions are limited to 2.5% of shoulder
span. Generic garments retain resting sleeves when arm joints are unavailable.

Regression coverage includes hidden elbows/wrists at initial acquisition,
confidence hysteresis, invalid torso coordinates, arms-up lower torso displacement,
depth jitter, tracking loss, and actual MediaPipe on a static-person camera fixture.
This does not establish real-webcam acceptance or photorealistic replacement.
Product-specific geometry/materials and full depth occlusion are still missing;
original clothing outside the virtual garment remains visible.
