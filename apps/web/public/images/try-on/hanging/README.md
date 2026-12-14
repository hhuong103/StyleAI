# Hanging garment collection

## Bright women's collection

Four additional cutouts are used only by the Women's Clothing collection on
`/try-on`. Generated with the built-in image generation tool.

- `mint-tweed-jacket.png` — mint tweed cropped jacket with ivory trim and pearl buttons.
- `butter-yellow-blazer.png` — butter yellow tailored blazer with long sleeves.
- `peach-maxi-dress.png` — peach pink maxi dress with a square neckline and long puffed sleeves.
- `sky-blue-maxi-dress.png` — sky blue maxi shirt dress with long sleeves.

The shared generation prompt requested one front-facing photorealistic garment
on one wooden hanger, portrait 2:3 framing, the complete garment visible, a
transparent background, youthful fashion colors and natural fabric detail.
Each asset used its corresponding subject description above. These generated
reference images are not calibrated retail garment scans.

Created with the built-in `image_gen` tool for `/try-on` only. Each transparent
PNG includes the garment and its physical wooden hanger in one image, so the
collar occludes the wooden shoulders naturally. No separate hanger is overlaid.
Original generated files remain in the Codex generated-images folder.

These are AI-generated display/reference images, not retail listings or calibrated
AR overlays. Photo-based try-on can use them as references; local AR requires a
separate verified garment-only asset.

## Prompt set

For navy-puffer, sage-overshirt, ivory-knit, denim-jacket, camel-trench,
rose-boucle, black-biker and cream-blazer, the exact common template was:

> Use case: product-mockup. Create one isolated photorealistic product cutout for a virtual clothing rack: SUBJECT. The garment is physically hanging on ONE realistic curved walnut wooden clothes hanger with thick rounded sloping shoulders supporting the fabric FROM INSIDE. The wood sits inside the collar, shoulder arms completely occluded by the garment, only the central wooden neck visible INSIDE the neckline. A short polished metal J hook extends above the wood. No separate floating hanger, no wood crossing in front of the chest. Straight-on front view, sleeves naturally hanging down with believable folds, no person, no mannequin, no rail, no text. Portrait 2:3 composition, transparent background with real alpha. Top of hook at x50% y2% of canvas, wooden neck at y9%, garment neck at y12%, entire hem visible, lowest hem at y95%, garment fits within x8%-92%. Soft neutral studio light, realistic material, no cast shadow background. A single garment only.

Subjects:

- navy-puffer: a men's navy down puffer jacket, horizontal quilting, zip front, hood folded back behind the neck
- sage-overshirt: a men's sage green utility overshirt jacket, pointed collar, two flap chest pockets, cotton twill
- ivory-knit: a men's ivory cable-knit cardigan, V neck, brown buttons, textured wool
- denim-jacket: a men's washed indigo denim trucker jacket, pointed collar, contrast stitching, chest pockets
- camel-trench: a women's camel belted trench coat, double breasted, notched lapels, knee length, tied belt
- rose-boucle: a women's cropped dusty rose bouclé jacket, round neck, pearl buttons, four patch pockets
- black-biker: a women's black leather biker jacket, asymmetric silver zip, notched lapels, fitted silhouette
- cream-blazer: a women's ivory tailored blazer, single button, sculpted waist, notched lapels

For rust-bomber, blue-shirt, olive-parka and lilac-puffer, the exact common template was:

> Use case product-mockup. ONE isolated photorealistic front view product cutout of SUBJECT, hanging naturally on one curved walnut wooden clothes hanger, thick rounded wooden shoulder arms completely INSIDE the garment and hidden under its shoulders, only the central wooden neck visible inside the neckline. Short polished metal J hook above the neck. Physical believable fabric draping, no floating garment or separate hanger. Transparent real alpha background, no rail, no mannequin, no text, no logos. Portrait 2:3 composition. Hook tip at x50% y2%, wooden neck at y9%, garment neckline at y12%, hem at y95%; keep entire garment inside x8%-92%. Neutral studio lighting, realistic material texture, single garment only.

- rust-bomber: a men's rust brown suede bomber jacket, ribbed hem and cuffs, silver zipper
- blue-shirt: a men's light blue Oxford button down shirt, long sleeves, natural cotton folds
- olive-parka: a women's olive green hooded parka, cinched drawstring waist, four pockets
- lilac-puffer: a women's cropped lilac quilted puffer jacket, high standing collar, voluminous sleeves
