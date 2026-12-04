import { test, expect } from "@playwright/test";
import { createPilotShirt } from "../src/lib/pilot-shirt-pattern";
import { PilotShirt } from "../src/lib/pilot-shirt";
import { readFile } from "node:fs/promises";

test("pilot shirt is one sewn surface with four open boundaries", () => {
  const geometry = createPilotShirt(),
    index = geometry.index!,
    position = geometry.getAttribute("position");
  const edges = new Map<string, { a: number; b: number; count: number }>(),
    adj = new Map<number, Set<number>>();
  for (let i = 0; i < index.count; i += 3) {
    const ids = [index.getX(i), index.getX(i + 1), index.getX(i + 2)];
    expect(new Set(ids).size).toBe(3);
    for (let j = 0; j < 3; j++) {
      const a = ids[j],
        b = ids[(j + 1) % 3],
        key = a < b ? `${a}:${b}` : `${b}:${a}`;
      const edge = edges.get(key) ?? { a, b, count: 0 };
      edge.count++;
      edges.set(key, edge);
      if (!adj.has(a)) adj.set(a, new Set());
      if (!adj.has(b)) adj.set(b, new Set());
      adj.get(a)!.add(b);
      adj.get(b)!.add(a);
    }
  }
  const components = (graph: Map<number, Set<number>>) => {
    const visited = new Set<number>();
    let count = 0;
    for (const node of graph.keys())
      if (!visited.has(node)) {
        count++;
        const queue = [node];
        while (queue.length) {
          const n = queue.pop()!;
          if (visited.has(n)) continue;
          visited.add(n);
          queue.push(...graph.get(n)!);
        }
      }
    return count;
  };
  expect(adj.size).toBe(position.count);
  expect(components(adj)).toBe(1);
  const boundaries = new Map<number, Set<number>>();
  for (const { a, b, count } of edges.values()) {
    expect(count).toBeLessThanOrEqual(2);
    if (count === 1) {
      if (!boundaries.has(a)) boundaries.set(a, new Set());
      if (!boundaries.has(b)) boundaries.set(b, new Set());
      boundaries.get(a)!.add(b);
      boundaries.get(b)!.add(a);
    }
  }
  expect(components(boundaries)).toBe(4);
  for (const neighbors of boundaries.values()) expect(neighbors.size).toBe(2);
  geometry.dispose();
});

test("pilot survives standing, raised arms, turning and tracking loss", () => {
  const shirt = new PilotShirt();
  const pose = Array.from({ length: 33 }, () => ({
    x: 0.5,
    y: 0.5,
    z: 0,
    visibility: 1,
  }));
  for (const [i, x, y] of [
    [12, 0.35, 0.25],
    [11, 0.65, 0.25],
    [14, 0.3, 0.48],
    [13, 0.7, 0.48],
    [24, 0.38, 0.72],
    [23, 0.62, 0.72],
  ])
    Object.assign(pose[i], { x, y });
  let now = 1000;
  for (const phase of ["standing", "raised", "turn"]) {
    if (phase === "raised") {
      pose[14].y = 0.1;
      pose[13].y = 0.1;
    }
    if (phase === "turn") {
      pose[11].z = -0.12;
      pose[12].z = 0.12;
    }
    for (let i = 0; i < 20; i++) {
      now += 66;
      expect(shirt.update(pose, 640, 480, now)).toBe(true);
    }
    const values = shirt.geometry.getAttribute("position").array;
    expect(Array.from(values).every(Number.isFinite)).toBe(true);
    expect(Math.max(...values.map(Math.abs))).toBeLessThan(1500);
  }
  pose[11].visibility = 0;
  expect(shirt.update(pose, 640, 480, now + 66)).toBe(false);
  expect(shirt.mesh.visible).toBe(false);
  shirt.dispose();
});

test("inspect pilot front side and back", async ({ page }) => {
  const geometry = createPilotShirt();
  const data = JSON.stringify(geometry.toJSON());
  geometry.dispose();
  await page.route("**/__pilot/three.*.js", async (route) => {
    const name = new URL(route.request().url()).pathname.split("/").pop()!;
    await route.fulfill({
      contentType: "application/javascript",
      body: await readFile(`node_modules/three/build/${name}`, "utf8"),
    });
  });
  await page.route("**/pilot-inspection", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><body style="margin:0;background:#e7ebed"><script type="module">
    import * as THREE from '/__pilot/three.module.js';
    const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setSize(1100,650);document.body.append(renderer.domElement);
    renderer.setClearColor(0xe7ebed);const scene=new THREE.Scene();scene.add(new THREE.HemisphereLight(0xffffff,0x667788,2));
    const light=new THREE.DirectionalLight(0xffffff,3);light.position.set(-2,3,5);scene.add(light);
    const geometry=new THREE.BufferGeometryLoader().parse(${data});geometry.translate(0,-.5,0);
    [0,Math.PI/2,Math.PI].forEach((rotation,i)=>{const mesh=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({color:0xe6dfca,roughness:.97,side:THREE.DoubleSide}));mesh.scale.y=-1;mesh.rotation.y=rotation;mesh.position.x=(i-1)*1.9;scene.add(mesh);});
    const camera=new THREE.PerspectiveCamera(35,1100/650,.1,100);camera.position.set(0,.2,6.2);camera.lookAt(0,0,0);renderer.render(scene,camera);window.ready=true;
  </script></body></html>`,
    }),
  );
  await page.goto("/pilot-inspection");
  await page.waitForFunction(() =>
    Boolean((window as Window & { ready?: boolean }).ready),
  );
  await page
    .locator("canvas")
    .screenshot({ path: "test-results/pilot-front-side-back.png" });
});

function standingPose() {
  const pose = Array.from({ length: 33 }, () => ({
    x: 0.5,
    y: 0.5,
    z: 0,
    visibility: 1,
  }));
  for (const [i, x, y] of [
    [12, 0.35, 0.25],
    [11, 0.65, 0.25],
    [14, 0.3, 0.48],
    [13, 0.7, 0.48],
    [24, 0.38, 0.72],
    [23, 0.62, 0.72],
  ])
    Object.assign(pose[i], { x, y });
  return pose;
}

test("stationary torso renders with both elbows and wrists invisible from the first frame", () => {
  const shirt = new PilotShirt(),
    pose = standingPose();
  for (const i of [13, 14, 15, 16])
    Object.assign(pose[i], { visibility: 0, x: NaN, y: NaN });
  for (let i = 0; i < 60; i++)
    expect(shirt.update(pose, 640, 480, 1000 + i * 66)).toBe(true);
  expect(
    Array.from(shirt.geometry.getAttribute("position").array).every(
      Number.isFinite,
    ),
  ).toBe(true);
  pose[11].visibility = 0.4;
  expect(shirt.update(pose, 640, 480, 4960)).toBe(true);
  shirt.hide();
  expect(shirt.update(pose, 640, 480, 5026)).toBe(false);
  pose[11].visibility = 1;
  expect(shirt.update(pose, 640, 480, 5092)).toBe(true);
  pose[24].x = NaN;
  expect(shirt.update(pose, 640, 480, 5158)).toBe(false);
  shirt.dispose();
});

test("3D lower torso and hem stay attached when arms rise, including initial acquisition", () => {
  const rest = createPilotShirt(),
    reference = rest.getAttribute("position");
  const low = new PilotShirt(),
    high = new PilotShirt();
  const down = standingPose(),
    up = standingPose();
  up[13].y = up[14].y = 0.05;
  up[13].x = 0.82;
  up[14].x = 0.18;
  for (let i = 0; i < 30; i++) {
    low.update(down, 640, 480, 1000 + i * 66);
    high.update(up, 640, 480, 1000 + i * 66);
  }
  const a = low.geometry.getAttribute("position"),
    b = high.geometry.getAttribute("position");
  let max = 0;
  for (let i = 0; i < reference.count; i++)
    if (reference.getY(i) >= 0.54)
      max = Math.max(
        max,
        Math.hypot(
          a.getX(i) - b.getX(i),
          a.getY(i) - b.getY(i),
          a.getZ(i) - b.getZ(i),
        ),
      );
  expect(max).toBeLessThan(10); // < 5% of 192px shoulder span
  low.dispose();
  high.dispose();
  rest.dispose();
});

test("depth noise is filtered and does not leak through tracking reacquisition", async () => {
  const { PoseSmoother } = await import("../src/lib/pose-smoothing");
  const filter = new PoseSmoother();
  let error = 0;
  for (let i = 0; i < 60; i++) {
    const p = filter.update(
      [{ x: 0.5, y: 0.5, z: i % 2 ? 0.004 : -0.004, visibility: 1 }],
      1000 + i * 66,
    )!;
    if (i >= 20) error += Math.abs(p[0].z!);
  }
  expect(error / 40).toBeLessThan(0.002);
  filter.update(undefined, 5000);
  expect(
    filter.update([{ x: 0.5, y: 0.5, z: 0.2, visibility: 1 }], 5066)![0].z,
  ).toBe(0.2);
});
