import { reliablePoint, type Point } from "./pose-fit";

const alpha = (cutoff: number, dt: number) =>
  1 / (1 + 1 / (2 * Math.PI * cutoff * dt));
/** One Euro: strong filtering at rest, faster response during motion.
 * Coordinates are normalized, timestamps are milliseconds. Never reuse joints
 * across visibility loss, long gaps or a new tracking acquisition. */
export class PoseSmoother {
  private previous?: Point[];
  private derivative: { x: number; y: number; z: number }[] = [];
  private time = 0;
  reset() {
    this.previous = undefined;
    this.derivative = [];
    this.time = 0;
  }
  update(points: Point[] | undefined, now: number): Point[] | undefined {
    if (!points) {
      this.reset();
      return undefined;
    }
    const dt = (now - this.time) / 1000;
    if (!this.previous || dt <= 0 || dt > 0.25) {
      this.previous = points.map((p) => ({ ...p }));
      this.derivative = points.map(() => ({ x: 0, y: 0, z: 0 }));
      this.time = now;
      return this.previous;
    }
    const previous = this.previous;
    this.previous = points.map((p, i) => {
      const old = previous[i];
      if (!reliablePoint(p, 0.35) || !reliablePoint(old, 0.35)) {
        this.derivative[i] = { x: 0, y: 0, z: 0 };
        return { ...p };
      }
      const d = this.derivative[i] ?? { x: 0, y: 0, z: 0 };
      const da = alpha(1, dt);
      d.x += da * ((p.x - old.x) / dt - d.x);
      d.y += da * ((p.y - old.y) / dt - d.y);
      d.z += da * (((p.z ?? 0) - (old.z ?? 0)) / dt - d.z);
      this.derivative[i] = d;
      const a = alpha(1.2 + 8 * Math.hypot(d.x, d.y, d.z), dt);
      return {
        ...p,
        x: old.x + a * (p.x - old.x),
        y: old.y + a * (p.y - old.y),
        ...(p.z === undefined
          ? {}
          : { z: (old.z ?? p.z) + a * (p.z - (old.z ?? p.z)) }),
      };
    });
    this.time = now;
    return this.previous;
  }
}
