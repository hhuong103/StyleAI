# Vell AR Asset Dataset v1

Six AI-generated individual garments, created with built-in ImageGen.
Files: tshirt.png, shirt.png, hoodie.png, jacket.png, pants.png, dress.png.
All files are original 1086 × 1448 RGBA PNGs, exact portrait 3:4, with genuine
transparent alpha. No resizing or upscaling was applied. Generation prompts are
preserved verbatim in prompts.json. These are generated concepts, not replicas
of existing retail products. No prices or physical sizes are assigned.

manifest.json contains IDs, layers, manual preview alignment defaults and
normalized landmark estimates. Coordinates use the full PNG canvas, origin at
top-left; imageLeft/imageRight are viewer-relative. Landmark annotations are
initial manual estimates, not validated body calibration or a warping mesh.
Transparent edges may need further matting QA before production compositing.

The application uses these images independently of Collection. The camera
renderer remains manual 2D alignment; automatic landmark detection, occlusion
and warping require a separate engine. This is a six-item starter dataset,
not a training dataset or a full eleven-category collection.
