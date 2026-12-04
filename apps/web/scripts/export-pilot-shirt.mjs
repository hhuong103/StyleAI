import { writeFile, mkdir } from "node:fs/promises";
import * as THREE from "three";
import { GLTFExporter } from "three/addons/exporters/GLTFExporter.js";
import { createPilotShirt } from "../src/lib/pilot-shirt-pattern.ts";

globalThis.FileReader = class {
  readAsArrayBuffer(blob) {
    blob.arrayBuffer().then((value) => {
      this.result = value;
      this.onloadend?.();
    });
  }
  readAsDataURL(blob) {
    blob.arrayBuffer().then((value) => {
      this.result = `data:${blob.type};base64,${Buffer.from(value).toString("base64")}`;
      this.onloadend?.();
    });
  }
};
const scene = new THREE.Scene();
const geometry = createPilotShirt();
// Export Y-up in approximate metres; live fitting uses the same unitless source.
geometry.scale(0.46, -0.6, 0.46);
geometry.translate(0, 1.4, 0);
// Baking a reflection into vertices also reverses winding; keep faces outward.
const index = geometry.index;
for (let i = 0; i < index.count; i += 3) {
  const b = index.getX(i + 1);
  index.setX(i + 1, index.getX(i + 2));
  index.setX(i + 2, b);
}
const mesh = new THREE.Mesh(
  geometry,
  new THREE.MeshStandardMaterial({
    color: 0xe6dfca,
    roughness: 0.97,
    side: THREE.DoubleSide,
  }),
);
mesh.name = "Vell pilot tee - original connected sewing pattern";
mesh.userData = {
  status: "prototype",
  source: "Original procedural pattern, not reconstructed from product photo",
  units: "metres, illustrative size",
  openings: ["neck", "left cuff", "right cuff", "hem"],
};
scene.add(mesh);
const data = await new GLTFExporter().parseAsync(scene, { binary: true });
await mkdir("public/models/garments", { recursive: true });
await writeFile("public/models/garments/vell-pilot-tee.glb", Buffer.from(data));
console.log(
  `Exported ${geometry.getAttribute("position").count} vertices; ${geometry.index.count / 3} triangles; ${data.byteLength} bytes`,
);
