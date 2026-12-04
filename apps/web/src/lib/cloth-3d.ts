import * as THREE from "three";
import { reliablePoint, type Point } from "./pose-fit";
import type { Outfit } from "./clothing-rack";
import { PilotShirt } from "./pilot-shirt";

type Tube = {
  geometry: THREE.BufferGeometry;
  mesh: THREE.Mesh;
  positions: THREE.Vector3[];
  previous: THREE.Vector3[];
};
const rings = 16,
  sides = 24;
/** Parametric cloth shells with Verlet integration, structural constraints and
 * elliptical body collision. Units are video pixels; this is visual AR, not sizing. */
export class Cloth3D {
  private renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
  private scene = new THREE.Scene();
  private camera = new THREE.OrthographicCamera();
  private tubes = new Map<string, Tube>();
  private last = 0;
  private pilot = new PilotShirt();
  constructor() {
    this.renderer.setClearColor(0, 0);
    this.pilot.hide();
    this.scene.add(this.pilot.mesh);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x59616a, 2));
    const light = new THREE.DirectionalLight(0xffffff, 2);
    light.position.set(-200, -400, 800);
    this.scene.add(light);
  }
  private tube(key: string, color: number) {
    let tube = this.tubes.get(key);
    if (tube) return tube;
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(
        new Float32Array((rings + 1) * sides * 3),
        3,
      ),
    );
    const indices: number[] = [];
    for (let r = 0; r < rings; r++)
      for (let j = 0; j < sides; j++) {
        const a = r * sides + j,
          b = r * sides + ((j + 1) % sides),
          c = a + sides,
          d = b + sides;
        indices.push(a, c, b, b, c, d);
      }
    geometry.setIndex(indices);
    const mesh = new THREE.Mesh(
      geometry,
      new THREE.MeshStandardMaterial({
        color,
        roughness: 0.92,
        side: THREE.DoubleSide,
      }),
    );
    mesh.frustumCulled = false;
    this.scene.add(mesh);
    tube = { geometry, mesh, positions: [], previous: [] };
    this.tubes.set(key, tube);
    return tube;
  }
  render(pose: Point[], outfit: Outfit, w: number, h: number, now: number) {
    if (
      this.renderer.domElement.width !== w ||
      this.renderer.domElement.height !== h
    )
      this.renderer.setSize(w, h, false);
    Object.assign(this.camera, {
      left: 0,
      right: w,
      top: h,
      bottom: 0,
      near: 0.1,
      far: 4000,
    });
    this.camera.position.set(0, 0, 1500);
    // Reflect the scene, not the projection: Three can then correct winding
    // using the negative world determinant, preserving front-face lighting.
    this.scene.scale.y = -1;
    this.scene.position.y = h;
    this.camera.updateProjectionMatrix();
    const dt = Math.min(0.033, Math.max(0.008, (now - this.last) / 1000));
    const reset = now - this.last > 250;
    this.last = now;
    const point = (id: number) =>
      new THREE.Vector3(
        pose[id].x * w,
        pose[id].y * h,
        -((pose[id] as Point & { z?: number }).z ?? 0) * w,
      );
    const mid = (a: number, b: number) =>
      point(a).add(point(b)).multiplyScalar(0.5);
    const span = point(11).distanceTo(point(12));
    const active = new Set<string>();
    let pilotActive = false;
    let count = 0;
    const build = (
      key: string,
      centers: THREE.Vector3[],
      radii: number[],
      depth: number,
      color: number,
    ) => {
      active.add(key);
      const tube = this.tube(key, color);
      tube.mesh.visible = true;
      const target: THREE.Vector3[] = [],
        axes: THREE.Vector3[] = [],
        origins: THREE.Vector3[] = [],
        widths: number[] = [];
      for (let r = 0; r <= rings; r++) {
        const t = (r / rings) * (centers.length - 1),
          segment = Math.min(centers.length - 2, Math.floor(t)),
          u = t - segment;
        const origin = centers[segment].clone().lerp(centers[segment + 1], u);
        const tangent = centers[segment + 1]
          .clone()
          .sub(centers[segment])
          .normalize();
        let axis = new THREE.Vector3(tangent.y, -tangent.x, 0).normalize();
        if (axis.lengthSq() < 0.1) axis = new THREE.Vector3(1, 0, 0);
        const radius = THREE.MathUtils.lerp(
          radii[segment],
          radii[segment + 1],
          u,
        );
        origins.push(origin);
        axes.push(axis);
        widths.push(radius);
        for (let j = 0; j < sides; j++) {
          const angle = (j / sides) * Math.PI * 2;
          target.push(
            origin
              .clone()
              .addScaledVector(axis, Math.cos(angle) * radius)
              .add(new THREE.Vector3(0, 0, Math.sin(angle) * radius * depth)),
          );
        }
      }
      if (reset || !tube.positions.length) {
        tube.positions = target.map((p) => p.clone());
        tube.previous = target.map((p) => p.clone());
      }
      for (let i = 0; i < target.length; i++) {
        const p = tube.positions[i],
          old = p.clone();
        p.add(p.clone().sub(tube.previous[i]).multiplyScalar(0.85));
        p.y += 250 * dt * dt;
        p.lerp(target[i], i < sides ? 0.9 : 0.16);
        tube.previous[i].copy(old);
      }
      for (let pass = 0; pass < 4; pass++) {
        for (let r = 0; r <= rings; r++)
          for (let j = 0; j < sides; j++) {
            const a = r * sides + j;
            for (const b of [
              r * sides + ((j + 1) % sides),
              ...(r < rings ? [a + sides] : []),
            ]) {
              const delta = tube.positions[b].clone().sub(tube.positions[a]),
                length = delta.length();
              if (length < 0.001) continue;
              const rest = target[a].distanceTo(target[b]);
              delta.multiplyScalar(((length - rest) / length) * 0.5);
              if (r > 0) tube.positions[a].add(delta);
              tube.positions[b].sub(delta);
            }
          }
        for (let i = 0; i < target.length; i++) {
          const r = Math.floor(i / sides),
            p = tube.positions[i];
          if (r === 0) {
            p.copy(target[i]);
            continue;
          }
          const offset = p.clone().sub(origins[r]),
            x = offset.dot(axes[r]),
            z = offset.z;
          const radius = widths[r] * 0.88,
            ellipse = Math.hypot(x / radius, z / (radius * depth));
          if (ellipse < 1 && ellipse > 0.001)
            p.addScaledVector(axes[r], x * (1 / ellipse - 1)).add(
              new THREE.Vector3(0, 0, z * (1 / ellipse - 1)),
            );
        }
      }
      const attribute = tube.geometry.getAttribute(
        "position",
      ) as THREE.BufferAttribute;
      tube.positions.forEach((p, i) => attribute.setXYZ(i, p.x, p.y, p.z));
      attribute.needsUpdate = true;
      tube.geometry.computeVertexNormals();
    };
    for (const item of Object.values(outfit)) {
      if (item.productId === "ar-v1-tshirt") {
        pilotActive = true;
        if (this.pilot.update(pose, w, h, now)) count++;
        continue;
      }
      const slot = item.metadata.slot,
        ids =
          slot === "bottom"
            ? [23, 24, 25, 26, 27, 28]
            : slot === "dress"
              ? [11, 12, 23, 24, 25, 26]
              : [11, 12, 23, 24];
      if (ids.some((i) => !reliablePoint(pose[i]))) continue;
      const color =
        slot === "bottom"
          ? 0x45464c
          : slot === "dress"
            ? 0x782737
            : slot === "outerwear"
              ? 0x304b6c
              : 0xdcd5bf;
      if (slot === "bottom") {
        for (const [hip, knee, ankle] of [
          [23, 25, 27],
          [24, 26, 28],
        ])
          build(
            item.productId + hip,
            [point(hip), point(knee), point(ankle)],
            [span * 0.23, span * 0.18, span * 0.16],
            0.85,
            color,
          );
      } else {
        build(
          item.productId,
          [
            mid(11, 12),
            mid(23, 24),
            ...(slot === "dress" ? [mid(25, 26)] : []),
          ],
          [span * 0.52, span * 0.48, ...(slot === "dress" ? [span * 0.7] : [])],
          0.55,
          color,
        );
        if (slot !== "dress")
          for (const [s, e, c] of [
            [12, 14, 16],
            [11, 13, 15],
          ]) {
            const short = item.metadata.landmarks?.sleeveEnd?.[0] === 1;
            const shoulder = point(s);
            const down = mid(23, 24).sub(mid(11, 12));
            const elbow = reliablePoint(pose[e])
              ? point(e)
              : shoulder.clone().addScaledVector(down, 0.55);
            const wrist = reliablePoint(pose[c])
              ? point(c)
              : elbow.clone().addScaledVector(down, 0.45);
            build(
              item.productId + s,
              short
                ? [shoulder, shoulder.clone().lerp(elbow, 0.65)]
                : [shoulder, elbow, wrist],
              short
                ? [span * 0.19, span * 0.17]
                : [span * 0.19, span * 0.16, span * 0.12],
              0.85,
              color,
            );
          }
      }
      count++;
    }
    if (!pilotActive) this.pilot.hide();
    for (const [key, tube] of this.tubes)
      if (!active.has(key)) {
        this.scene.remove(tube.mesh);
        tube.geometry.dispose();
        (tube.mesh.material as THREE.Material).dispose();
        this.tubes.delete(key);
      }
    this.renderer.render(this.scene, this.camera);
    return { canvas: this.renderer.domElement, count };
  }
  resetTracking() {
    this.pilot.hide();
    this.last = 0;
    for (const tube of this.tubes.values()) {
      tube.mesh.visible = false;
      tube.positions = [];
      tube.previous = [];
    }
  }
  dispose() {
    this.pilot.dispose();
    for (const t of this.tubes.values()) {
      t.geometry.dispose();
      (t.mesh.material as THREE.Material).dispose();
    }
    this.renderer.dispose();
    this.renderer.forceContextLoss();
  }
}
