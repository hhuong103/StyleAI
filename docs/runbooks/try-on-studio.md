# Separate fitting room

Route: `/try-on`. `/vell/fitting-room` redirects here. The main navigation includes Try on. VELL studio is unchanged.

Three illustrative assets live in `apps/web/public/images/try-on/`: navy-puffer.png, orange-shell.png, green-hoodie.png. All are 1086 × 1448 (3:4), RGBA with actual transparency. Generated using the built-in imagegen tool, not the API CLI.

Prompt set: one navy hooded quilted puffer jacket; one burnt-orange technical rain jacket; one forest-green zip-front cotton hoodie. Shared specification: single isolated photorealistic garment, straight frontal orthographic symmetric centered full view, natural proportions, sleeves slightly outward, realistic fabric/seams/pockets/zipper/cuffs/hem, transparent portrait 3:4, no person/mannequin/hanger/accessories/text/logo/watermark/cast shadow/background.

Camera mode requests video only after an explicit click. No audio, uploads, inference calls or persistence. Tracks stop on close and unmount; a late permission grant after unmount is discarded. Users drag the transparent garment and adjust size. This is manual 2D compositing, NOT automatic body-landmark tracking, garment warping, occlusion, or size prediction. These require a separate pose/segmentation implementation. No invented price or retailer relationship is displayed.

Checks: `npm run typecheck`, `npm run build`, `npx playwright test --config playwright.try-on.config.ts`. The browser tests cover selection, downloads, images loading, camera denial, overflow and compatibility redirect on desktop and mobile. Physical camera fit/quality still requires a real webcam check.
