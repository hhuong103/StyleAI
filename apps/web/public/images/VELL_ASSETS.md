# VELL illustrative assets

- `vell-assistant/mira-stylist.webp`: built-in ImageGen, using the user's Mira screenshot as the visual reference. The prompt requested a photorealistic full-length boutique fashion advisor with long dark hair, a tailored ivory blazer, taupe trousers, loafers, a welcoming gesture, and a transparent background.

## Venue backdrops — 2026-11-21

Built-in ImageGen produced the four `vell-backdrop-{party,event,cafe,street}.webp` assets. The shared prompt called for a photorealistic 16:9 fashion editorial scene with an eye-level view, visible floor, and empty center for a full-body model, without people, signage, or UI. The scenes are an amber-lit rooftop cocktail party, a modern gala with a red carpet, a Parisian café with travertine and brass, and a fashion district at blue hour.

Generated with the built-in OpenAI ImageGen tool for this project on 2026-11-18. These are interface illustrations, not retailer merchandise photographs.

- `vell-studio.png`: empty photorealistic high-rise fashion studio; floor-to-ceiling glass windows, city and river skyline, gray concrete floor, taupe stone wall, no people or text.
- `vell-studio-editorial.webp`: built-in ImageGen; prompt: “Photorealistic wide landscape 16:9 background plate for virtual fashion studio VELL. Empty luxury editorial fashion photo studio, architectural ivory limewash cyclorama and pale sand microcement floor, one broad diffuse skylight, sculptural travertine plinth and neatly folded diffusion fabrics confined to far edges. Soft shadows, warm neutral whites, Vogue quality architectural photography. Center 65% empty, low detail neutral color behind a tall full body model, straight-on eye level camera, floor starts at 59 percent from top. No people, mannequins, text, logos or UI.”
- `vell-studio-runway.webp`: built-in ImageGen; prompt: “Photorealistic architectural wide landscape 16:9 background plate for virtual fashion studio VELL. Empty intimate high-fashion runway, dark charcoal architectural walls and matte gray floor, stainless steel side frames, elegant vertical light accents at the far edges and overhead stage rig. Center backdrop midtone smoky charcoal diffuse lighting, softly lit gray walking surface, editorial Paris Fashion Week atmosphere. Floor starts about 60 percent down, straight-on camera, central 65 percent empty and uncluttered. No people, mannequins, text, logos, UI, audience or flashy neon.”
- `vell-model.png`: fictional adult East Asian woman with a high bun, frontal full-body pose, black leather bomber, white cropped tee, olive cargo trousers, black boots, transparent background.
- `vell-sleep.png`: edit of `vell-model.png`; preserves the fictional model and pose, changes only the outfit to an ivory lounge top, taupe lounge pants and indoor slippers, transparent background.

The API bundles a copy of `vell-model.png` at `apps/api/assets/vell-model.png` as the identity reference for VELL virtual try-on.
- `vell-outfits/{denim,cream,grey,lavender,blue,formal,sage}.png`: generated illustrative edits using the fictional VELL model reference. These visuals are examples only; they are not product images or verified try-on results.

## Additional model presets — 2026-11-18

Six fictional adult models generated with OpenAI ImageGen, saved in `apps/api/assets/` and registered by `app.modules.vell.bootstrap`:
- `vell-minh.png`: male, short textured hair, lean build, relaxed casual outfit.
- `vell-marcus.png`: male, close-cropped hair, athletic build, knit polo and tailored trousers.
- `vell-alex.png`: male, wavy hair and beard, broader build, olive overshirt and boots.
- `vell-linh.png`: female, short bob, petite build, ivory blouse and beige trousers.
- `vell-amara.png`: female, natural curls, fuller build, cream tee and dark jeans.
- `vell-sofia.png`: female, mature appearance and wavy hair, sage shirt and cream trousers.
These are model reference illustrations, not evidence of successful garment inference or real product listings.

## Per-model wardrobes — 2026-11-18

Seven new transparent ImageGen atlases (`vell-outfits/models/*-atlas.png`) use the corresponding existing model reference: Alex, Minh, Marcus, Linh, Amara, Sofia, VELL Utility. Each atlas has six complete outfits in row order Everyday, Athletic, Sleep, Formal, Party, Street. The 42 self-contained SVG viewports embed the original generated PNG without changing its pixels. They show one cell per outfit. Source generation paths are recorded in `docs/wardrobe-sources.json`.

These are fictional editorial outfit illustrations. They are not verified retailer items or virtual try-on inference results. Existing Han shopping mappings must not be reused on them.

- `vell-fashion-studio-v2.png`: generated with built-in imagegen. Prompt: empty premium contemporary fashion photography studio, warm gray cyclorama, polished concrete, softbox and spotlight at edges, architectural strip lighting, clear center for full-body model; no people, text or logos.
