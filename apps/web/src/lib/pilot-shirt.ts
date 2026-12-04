import * as THREE from "three";
import { createPilotShirt } from "./pilot-shirt-pattern";
import { reliablePoint, type Point } from "./pose-fit";

/** Connected front/back panels. Pose drives the rest cage, not an image quad.
 * Distance constraints and separate torso/upper-arm colliders are approximate. */
export class PilotShirt {
  readonly geometry = createPilotShirt();
  readonly material = new THREE.MeshStandardMaterial({
    color: 0xe6dfca,
    roughness: 0.97,
    side: THREE.DoubleSide,
  });
  readonly mesh = new THREE.Mesh(this.geometry, this.material);
  private rest = Array.from(
    { length: this.geometry.getAttribute("position").count },
    (_, i) =>
      new THREE.Vector3().fromBufferAttribute(
        this.geometry.getAttribute("position"),
        i,
      ),
  );
  private positions: THREE.Vector3[] = [];
  private previous: THREE.Vector3[] = [];
  private edges: { a: number; b: number; length: number }[] = [];
  private last = 0;
  private scale = 0;
  private fittedLength = 0;
  constructor() {
    const index = this.geometry.index!;
    const seen = new Set<string>();
    for (let i = 0; i < index.count; i += 3)
      for (const [a, b] of [
        [index.getX(i), index.getX(i + 1)],
        [index.getX(i + 1), index.getX(i + 2)],
        [index.getX(i + 2), index.getX(i)],
      ]) {
        const key = a < b ? `${a}:${b}` : `${b}:${a}`;
        if (!seen.has(key)) {
          seen.add(key);
          this.edges.push({ a, b, length: 0 });
        }
      }
    // A repeatable cotton-knit micro bump, not a product texture.
    const size = 64,
      data = new Uint8Array(size * size * 4);
    for (let y = 0; y < size; y++)
      for (let x = 0; x < size; x++) {
        const v =
          128 +
          Math.round(
            24 * Math.sin((x * Math.PI) / 2) * Math.cos((y * Math.PI) / 2),
          );
        const i = (y * size + x) * 4;
        data[i] = data[i + 1] = data[i + 2] = v;
        data[i + 3] = 255;
      }
    const texture = new THREE.DataTexture(data, size, size);
    texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
    texture.repeat.set(32, 32);
    texture.needsUpdate = true;
    this.material.bumpMap = texture;
    this.material.bumpScale = 0.18;
    this.mesh.frustumCulled = false;
    this.mesh.name = "Vell original pilot tee — connected panels";
  }
  update(pose: Point[], w: number, h: number, now: number) {
    const required = [11, 12, 23, 24];
    const threshold = this.last && now - this.last <= 250 ? 0.35 : 0.5;
    if (required.some((i) => !reliablePoint(pose[i], threshold))) {
      this.mesh.visible = false;
      this.last = 0;
      return false;
    }
    const p = (i: number) =>
      new THREE.Vector3(
        pose[i].x * w,
        pose[i].y * h,
        -((pose[i] as Point & { z?: number }).z ?? 0) * w,
      );
    const left = p(12),
      right = p(11),
      shoulder = left.clone().lerp(right, 0.5),
      hip = p(24).lerp(p(23), 0.5);
    const across = right.clone().sub(left),
      span = across.length();
    across.normalize();
    const down = hip.clone().sub(shoulder);
    down.addScaledVector(across, -down.dot(across));
    const length = down.length();
    down.normalize();
    // Cross product retains yaw/roll, unlike the former screen-aligned tubes.
    const normal = across.clone().cross(down).normalize();
    if (span < 15 || length < 20 || normal.lengthSq() < 0.5) {
      this.mesh.visible = false;
      this.last = 0;
      return false;
    }
    const arm = (s: number, e: number) => {
      const origin = p(s);
      // Hidden elbows affect only their sleeve. A body-relative resting arm
      // also works on the very first frame, without a raised-arm calibration.
      const fallback = down
        .clone()
        .multiplyScalar(length * 0.55)
        .addScaledVector(across, (s === 12 ? -1 : 1) * span * 0.08);
      let axis = reliablePoint(pose[e]) ? p(e).sub(origin) : fallback;
      if (axis.length() < span * 0.15 || axis.length() > span * 1.5)
        axis = fallback;
      return {
        origin,
        axis,
        length: axis.length(),
        direction: axis.clone().normalize(),
      };
    };
    const arms = [arm(12, 14), arm(11, 13)];
    const targets = this.rest.map((v) => {
      const torso = shoulder
        .clone()
        .addScaledVector(across, v.x * span)
        .addScaledVector(down, v.y * length)
        .addScaledVector(normal, v.z * span);
      // Only the upper side belongs to a sleeve; the lower side/hem does not.
      const blend =
        THREE.MathUtils.smoothstep(Math.abs(v.x), 0.5, 0.58) *
        (1 - THREE.MathUtils.smoothstep(v.y, 0.52, 0.54));
      if (!blend) return torso;
      const sign = Math.sign(v.x),
        a = arms[sign < 0 ? 0 : 1];
      const restDirection = new THREE.Vector2(
        sign * 0.38 * span,
        0.26 * length,
      ).normalize();
      const dx = (v.x - sign * 0.5) * span,
        dy = (v.y - 0.04) * length;
      const along = dx * restDirection.x + dy * restDirection.y;
      const lateral = dx * -restDirection.y + dy * restDirection.x;
      const transverse = normal.clone().cross(a.direction).normalize();
      // Preserve the pattern's sleeve cross-section as the upper arm rotates.
      const sleeve = a.origin
        .clone()
        .addScaledVector(down, 0.04 * length)
        .addScaledVector(a.direction, along)
        .addScaledVector(transverse, lateral)
        .addScaledVector(normal, v.z * span);
      return torso.lerp(sleeve, blend);
    });
    const reset =
      !this.last ||
      now - this.last > 250 ||
      Math.abs(span - this.scale) > this.scale * 0.12 ||
      Math.abs(length - this.fittedLength) > this.fittedLength * 0.12;
    const elapsed = reset
      ? 1 / 60
      : Math.min(0.1, Math.max(0.001, (now - this.last) / 1000));
    const steps = Math.ceil(elapsed / (1 / 60));
    const dt = elapsed / steps;
    this.last = now;
    if (reset) {
      this.positions = targets.map((v) => v.clone());
      this.previous = targets.map((v) => v.clone());
      this.scale = span;
      this.fittedLength = length;
      this.edges.forEach((e) => {
        const delta = this.rest[e.a].clone().sub(this.rest[e.b]);
        e.length = Math.hypot(delta.x * span, delta.y * length, delta.z * span);
      });
    }
    const pins = this.rest.map((v) => v.y < 0.09 && Math.abs(v.x) < 0.52);
    for (let step = 0; step < steps; step++) {
      this.positions.forEach((v, i) => {
        const old = v.clone();
        v.add(
          v
            .clone()
            .sub(this.previous[i])
            .multiplyScalar(Math.pow(0.72, dt * 60)),
        );
        v.y += 120 * dt * dt;
        v.lerp(targets[i], pins[i] ? 1 : 1 - Math.pow(0.76, dt * 60));
        this.previous[i].copy(old);
      });
      for (let iteration = 0; iteration < 5; iteration++) {
        for (const e of this.edges) {
          const delta = this.positions[e.b].clone().sub(this.positions[e.a]),
            distance = delta.length();
          if (distance < 1e-5) continue;
          const wa = pins[e.a] ? 0 : 1,
            wb = pins[e.b] ? 0 : 1;
          if (!wa && !wb) continue;
          delta.multiplyScalar(
            (((distance - e.length) / distance) * 0.7) / (wa + wb),
          );
          this.positions[e.a].addScaledVector(delta, wa);
          this.positions[e.b].addScaledVector(delta, -wb);
        }
        this.positions.forEach((v, i) => {
          if (pins[i]) {
            v.copy(targets[i]);
            return;
          }
          const r = this.rest[i];
          if (Math.abs(r.x) < 0.46 && r.y > 0.16) {
            const center = shoulder
              .clone()
              .lerp(hip, THREE.MathUtils.clamp(r.y, 0, 1));
            const offset = v.clone().sub(center),
              x = offset.dot(across),
              z = offset.dot(normal);
            const rx = span * 0.43,
              rz = span * 0.16,
              ratio = Math.hypot(x / rx, z / rz);
            if (ratio < 1 && ratio > 1e-5)
              v.addScaledVector(across, x * (1 / ratio - 1)).addScaledVector(
                normal,
                z * (1 / ratio - 1),
              );
          }
          if (Math.abs(r.x) > 0.52 && r.y < 0.54) {
            const a = arms[r.x < 0 ? 0 : 1],
              t = THREE.MathUtils.clamp(
                v.clone().sub(a.origin).dot(a.direction),
                0,
                a.length,
              );
            const center = a.origin.clone().addScaledVector(a.direction, t),
              offset = v.clone().sub(center),
              distance = offset.length(),
              radius = span * 0.095;
            if (distance < radius && distance > 1e-5)
              v.copy(center).addScaledVector(offset, radius / distance);
          }
          // Bound solver divergence after abrupt poses instead of stretching the hem.
          const displacement = v.clone().sub(targets[i]);
          const limit = span * (r.y >= 0.54 ? 0.025 : 0.12);
          if (displacement.length() > limit)
            v.copy(targets[i]).add(displacement.setLength(limit));
        });
      }
    }
    const attribute = this.geometry.getAttribute(
      "position",
    ) as THREE.BufferAttribute;
    this.positions.forEach((v, i) => attribute.setXYZ(i, v.x, v.y, v.z));
    attribute.needsUpdate = true;
    this.geometry.computeVertexNormals();
    this.mesh.visible = true;
    return true;
  }
  hide() {
    this.mesh.visible = false;
    this.last = 0;
  }
  dispose() {
    this.geometry.dispose();
    this.material.bumpMap?.dispose();
    this.material.dispose();
  }
}
