# Virtual Clothing Rack implementation and verification

Implemented 2026-12-02 in the existing Vell application at `/try-on`.
`/vell/fitting-room` retains its existing redirect. Collection now links to the rack.
The supplied Downloads specification is copied unchanged to
`docs/virtual-clothing-rack-spec.md`, which was previously absent.

## Architecture and scope

The existing application uses Next.js App Router, React, TypeScript, React Query,
FastAPI and SQLAlchemy. The rack reuses the catalog REST endpoint and IDs, the
existing dialog (focus management and Escape handling), the fitting-room visual
styles, and browser camera APIs. It adds no frontend dependencies or generated
garment products. Existing AI job-based Vell try-on and voice modules are unchanged.

Data flow:

1. `GET /api/v1/products` loads all catalog pages, with cancellation and a
   20-second timeout per request. React Query caches the collection for one minute.
2. `toRackProduct` adapts existing IDs, categories, prices, colors, descriptions
   and available variants to the rack contract. Unknown categories are added to
   navigation automatically. No production fallback inventory is invented.
3. Selection is remembered independently per category. The carousel renders at
   most seven nearby garments and preloads immediate neighbors' images.
4. Try On Now validates availability and the dedicated asset contract, then
   hands `{ productId, name, arAsset, metadata }` to `TryOnEngine.apply`.
5. The current adapter maintains a real outfit state and renders an explicitly
   manual 2D camera overlay. The same selection contract can drive a future
   real-time tracking renderer. Camera lifetime is independent of selection.

## Specification coverage

| Section | Implementation and verification |
| --- | --- |
| 1. Objective | Interactive horizontal rack replaces the three illustrative garments in the active fitting-room route. |
| 2. Layout | Neutral showroom background, shared horizontal rail, reusable SVG hanger, natural shadows, no product cards; images use object-fit contain. Desktop/mobile screenshots inspected. |
| 3. Center focus | Selected product is front-facing and largest. Offset determines scale, perspective rotation and stacking order; transform origins remain attached to the rail. |
| 4. Interaction | Mouse dragging, native touch swiping, left/right keys, previous/next buttons, side-product selection, center-product details, cyclic selection and snap on release. Pointer cancellation is handled. Automated mouse/touch tests pass. |
| 5. Motion | CSS transform/opacity easing, hover response and product information fade; drag follows pointer without transition delay. Reduced-motion disables transitions and animation. |
| 6. Product information | Name, VND price, category, color, description, available sizes, details dialog, existing product-page link and Try On Now all follow the selected ID. |
| 7. Assets | Explicit front/left/right/AR fields and bounded alignment metadata; missing side views fall back to front plus perspective. Missing/broken images have a textual fallback. Catalog images are never inferred to be AR assets. |
| 8. Categories | All eleven specified groups, plus unknown catalog groups; empty state, selection restoration and outfit retention across switches. |
| 9. Try-on | Stable product ID and verified resource handoff, camera permission/error/retry/cleanup, layer replacement without restarting camera. Tops preserve bottoms/outerwear/shoes; dresses replace top/bottom; top or bottom removes a dress. Missing asset configuration is disclosed. Automatic body tracking is not implemented or claimed. |
| 10. Data | Dedicated typed RackProduct, RackAssets, GarmentMetadata and TryOnEngine contracts; backend product output enriched with optional validated assets. Existing PostgreSQL-backed catalog remains the source. |
| 11. Responsive | Desktop, tablet and mobile configurations; clipped rack viewport, horizontally scrollable category navigation, contained page width and accessible action controls. |
| 12. Technical | Existing React/Next/TypeScript architecture, custom CSS 2.5D carousel and React state; separate data, carousel and camera modules; bounded rendering, image preload/cache, loading/error/empty/reduced-motion states. |
| 13. Constraints | Catalog IDs/data and existing design/dialog reused. No GPU/AI generation for rack effects, no schema migration or changes to unrelated Vell services. |
| 14. Acceptance | Rail, selection, dragging/swiping/clicks, center focus, side perspective, updating information, details, correct try-on ID/asset, responsive behavior and data-driven extensibility are exercised by tests and source review. Real catalog AR assets and a real-time engine remain explicit deployment prerequisites. |

## Registering production assets

`apps/api/app/modules/catalog/rack-assets.json` is a deployment manifest keyed by
the **existing database Product.id**, not a product slug or display name. It is
intentionally `{}` because no catalog-to-AR mapping has been verified.

Illustrative configuration shape only (do not use the placeholder as a product ID):

```json
{
  "<existing Product.id>": {
    "frontImage": "/media/uploads/front.png",
    "leftImage": null,
    "rightImage": null,
    "arAsset": "/media/uploads/garment-transparent.png",
    "tryOnEnabled": true,
    "metadata": {
      "slot": "top",
      "x": 50,
      "y": 40,
      "width": 40,
      "anchorX": 50,
      "anchorY": 50,
      "zIndex": 2
    }
  }
}
```

Coordinates and width are percentages of the preview viewport; anchors are
percentages of the garment image. Slots are `top`, `bottom`, `outerwear`, `dress`,
`shoes`. Higher zIndex layers render above lower layers. The preview mirrors the
camera image; positions refer to the displayed viewport.

Verify that the AR PNG is transparent, depicts the exact product, has no hanger,
and is correctly cropped/calibrated. These visual properties require asset QA;
the schema validates structure, local paths, extension, slots and bounds, not
image semantics. Invalid enabled configurations are rejected. Restart API workers
after editing the cached manifest. A future database asset table can replace the
manifest provider without changing frontend selection contracts.

## Files

Created:

- `apps/api/app/modules/catalog/rack_assets.py`: validated asset provider.
- `apps/api/app/modules/catalog/rack-assets.json`: empty production asset registry.
- `apps/api/tests/test_rack_assets.py`: validation tests.
- `apps/web/src/lib/clothing-rack.ts`: types, catalog adapter, categories, outfit conflicts.
- `apps/web/src/components/try-on/clothing-carousel.tsx`: carousel, hanger and resilient images.
- `apps/web/src/components/try-on/live-fitting-preview.tsx`: camera lifecycle and layered manual preview.
- `apps/web/playwright.rack.config.ts`: isolated rack test configuration.
- `docs/virtual-clothing-rack-spec.md`: supplied specification.
- `docs/virtual-clothing-rack-implementation.md`: this report.

Modified:

- `apps/web/src/components/try-on/fitting-room.tsx`: orchestration, categories, details and engine handoff.
- `apps/web/src/app/try-on/try-on.css`: responsive rack/preview styles.
- `apps/web/src/components/catalog-screen.tsx`: Collection entry link.
- `apps/api/app/modules/catalog/repository.py`: asset metadata in product serialization.
- `apps/api/app/core/outputs.py`: public asset schema.
- `contracts/openapi.json`, `packages/api-client/schema.d.ts`, `apps/web/src/lib/schema.d.ts`: scoped contract/type updates.
- `apps/web/tests/try-on.spec.ts`: replaces obsolete three-demo-garment tests with catalog-backed rack tests.

## Verification

- `npm run typecheck`: passed.
- `npm run build`: passed.
- `pytest tests/test_rack_assets.py tests/test_catalog_visibility.py -q`: 22 passed.
- Rack Playwright suite: 27 passed (18 desktop/mobile and 9 tablet). Fixtures
  mock only network/catalog and camera hardware; UI,
  Pointer Events, native touch dispatch, dialogs, state and cleanup are real.
- Browser checks cover details, selection, keyboard, mouse and native touch,
  category restoration/empty categories, overflow, paginated data, side images,
  missing images, server retry, AR unavailability, camera denial, resizing,
  conflict replacement, media cleanup, late permission results, legacy redirect
  and reduced motion.
- Screenshots are emitted to `apps/web/test-results/rack-<project>.png` (ignored
  test artifacts). Test fixture images are deliberately not production mappings.

Run in `apps/web` with `npx playwright test --config playwright.rack.config.ts`.
If Playwright's Windows web-server teardown hangs, run `npm run dev -- --port 3100`
separately and set `RACK_BASE_URL=http://127.0.0.1:3100` for the test command.

## Remaining limitations

### Updating the running Docker application

Local source edits and `npm run build` do not update the Compose web image.
For an existing running stack, deploy this feature with
`docker compose up -d --build --no-deps web api` from the repository root.
This updates the rack UI and product asset contract without rebuilding workers
or replacing database/media volumes. Open the existing proxy port (currently
`http://localhost:3002/try-on`) and reload the page. The updated header says
`VELL / THE FITTING ROOM` and includes garment category navigation; the old
`The Alpine Puffer` demo is not a deployment verification target.

### Product and verification limitations

- Production products cannot enter camera try-on until their verified asset and
  metadata entries are supplied. No successful try-on is simulated for them.
- The implemented renderer is manual 2D compositing, not pose tracking,
  occlusion, cloth simulation, body measurement or fit prediction. Real-time
  integration has a typed boundary but needs a separate engine implementation.
- Catalog photos with existing backgrounds are preserved; premium floating
  showroom presentation depends on curated transparent front/side assets.
- Outfit state survives category changes and camera close/reopen within this
  mounted page; reload persistence was not required and is not implemented.
- Browser tests use synthetic camera streams and catalog fixtures. Physical
  camera testing, live PostgreSQL integration and Safari/Firefox have not been
  verified in this task. No reference video was supplied, so video-level visual
  fidelity cannot be assessed.
- Existing multiple-lockfile build warning and Starlette/httpx deprecation remain.
  The local API environment needed its missing `av` and `numpy` dependencies
  installed to run verification; project dependency manifests were unchanged.
