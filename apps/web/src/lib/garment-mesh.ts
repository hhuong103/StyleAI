import type { FitAnchors, Point } from "./pose-fit";
type XY = [number, number];
export type Mesh = { source: XY[]; target: XY[]; triangles: number[][] };
const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const clamp = (v: number) => Math.max(0, Math.min(1, v));
const visible = (p: Point | undefined) => !!p && (p.visibility ?? 0) > 0.65;

/** Piecewise sleeve deformation in source-image space; the torso remains
 * attached to shoulders/hips. No image generation or inferred clothing removal. */
export function garmentMesh(
  pose: Point[],
  anchors: FitAnchors,
  matrix: number[],
  w: number,
  h: number,
): Mesh | null {
  // A hidden wrist must not suppress an otherwise clearly detected torso.
  if (![11, 12, 23, 24].every((i) => visible(pose[i]))) return null;
  const apply = (x: number, y: number): XY => [
    matrix[0] * x + matrix[2] * y + matrix[4],
    matrix[1] * x + matrix[3] * y + matrix[5],
  ];
  const pixel = (id: number): XY => [pose[id].x * w, pose[id].y * h];
  const shoulderSpan = Math.hypot(
    (pose[11].x - pose[12].x) * w,
    (pose[11].y - pose[12].y) * h,
  );
  const source: XY[] = [],
    target: XY[] = [],
    triangles: number[][] = [];
  const columns = 18,
    rows = 24;
  function warp(x: number, y: number): XY {
    let base = apply(x, y);
    const sl = anchors.imageLeftShoulder,
      sr = anchors.imageRightShoulder;
    const hl = anchors.imageLeftHem,
      hr = anchors.imageRightHem;
    // Map BOTH hem endpoints to the hips, not just the hem's midpoint.
    // The former affine fit reused shoulder width at the waist, leaving the
    // entire lower torso outside a narrow body.
    if (sl && sr && hl && hr) {
      const t = clamp(
        (y - (sl[1] + sr[1]) / 2) / ((hl[1] + hr[1] - sl[1] - sr[1]) / 2),
      );
      const sourceLeft = mix(sl[0], hl[0], t),
        sourceRight = mix(sr[0], hr[0], t);
      const horizontal = (x - sourceLeft) / (sourceRight - sourceLeft);
      const a = pixel(12),
        b = pixel(11),
        c = pixel(24),
        d = pixel(23);
      const lx = mix(a[0], c[0], t),
        ly = mix(a[1], c[1], t);
      const rx = mix(b[0], d[0], t),
        ry = mix(b[1], d[1], t);
      if (y >= (sl[1] + sr[1]) / 2 && y <= (hl[1] + hr[1]) / 2)
        base = [mix(lx, rx, horizontal), mix(ly, ry, horizontal)];
    }
    const side = x < 0.5 ? "Left" : "Right";
    const shoulder = anchors[`image${side}Shoulder`],
      cuff = anchors[`image${side}Cuff`];
    if (!shoulder || !cuff) return base;
    // Sleeve influence must end at the source cuff. Previously fraction was
    // clamped to 1 while weight stayed 1 all the way down to the hem. Raising
    // either arm therefore dragged the garment's lower side up to that arm.
    // A short transition band avoids a discontinuity across grid triangles.
    const cuffFade = clamp((cuff[1] + 0.04 - y) / 0.08);
    if (!cuffFade) return base;
    const left = side === "Left",
      ids = left ? [12, 14, 16] : [11, 13, 15];
    // Fall back to the torso-aligned resting sleeve on this side only.
    // Do not fabricate or retain stale joint coordinates behind the body.
    if (!visible(pose[ids[1]]) || !visible(pose[ids[2]])) return base;
    const short = anchors.sleeveEnd?.[0] === 1;
    const s = pixel(ids[0]),
      e = pixel(ids[1]),
      wrist = pixel(ids[2]);
    const end: XY = short
      ? [mix(s[0], e[0], 0.65), mix(s[1], e[1], 0.65)]
      : wrist;
    const fraction = clamp((y - shoulder[1]) / (cuff[1] - shoulder[1]));
    const srcCenter = mix(shoulder[0], cuff[0], fraction);
    // Only pixels outside the torso-side seam belong to the sleeve.
    const hem = anchors[`image${side}Hem`] ?? shoulder;
    const seam = mix(
      shoulder[0],
      hem[0],
      clamp((y - shoulder[1]) / (hem[1] - shoulder[1])),
    );
    const weight =
      clamp((left ? seam - x : x - seam) / 0.035) *
      clamp((y - shoulder[1] + 0.04) / 0.08) *
      cuffFade;
    if (!weight) return base;
    const t = short
      ? fraction
      : fraction < 0.52
        ? fraction / 0.52
        : (fraction - 0.52) / 0.48;
    const a = short ? s : fraction < 0.52 ? s : e,
      b = short ? end : fraction < 0.52 ? e : end;
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (length < 5) return base;
    const normal: XY = [(b[1] - a[1]) / length, -(b[0] - a[0]) / length];
    const cross =
      ((x - srcCenter) * shoulderSpan) /
      Math.abs(anchors.imageRightShoulder[0] - anchors.imageLeftShoulder[0]);
    const dest: XY = [
      mix(a[0], b[0], t) + normal[0] * cross,
      mix(a[1], b[1], t) + normal[1] * cross,
    ];
    return [mix(base[0], dest[0], weight), mix(base[1], dest[1], weight)];
  }
  for (let row = 0; row <= rows; row++)
    for (let col = 0; col <= columns; col++) {
      const x = col / columns,
        y = row / rows;
      source.push([x, y]);
      target.push(warp(x, y));
    }
  for (let row = 0; row < rows; row++)
    for (let col = 0; col < columns; col++) {
      const a = row * (columns + 1) + col,
        b = a + 1,
        c = a + columns + 1,
        d = c + 1;
      triangles.push([a, b, c], [b, d, c]);
    }
  return { source, target, triangles };
}

export function drawGarmentMesh(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  mesh: Mesh,
) {
  for (const triangle of mesh.triangles) {
    const [p, q, r] = triangle.map(
      (i) =>
        mesh.source[i].map(
          (v, j) => v * (j ? image.height : image.width),
        ) as XY,
    );
    const [a, b, c] = triangle.map((i) => mesh.target[i]);
    const determinant =
      (q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1]);
    if (Math.abs(determinant) < 0.001) continue;
    const m0 =
      ((b[0] - a[0]) * (r[1] - p[1]) - (c[0] - a[0]) * (q[1] - p[1])) /
      determinant;
    const m1 =
      ((b[1] - a[1]) * (r[1] - p[1]) - (c[1] - a[1]) * (q[1] - p[1])) /
      determinant;
    const m2 =
      ((c[0] - a[0]) * (q[0] - p[0]) - (b[0] - a[0]) * (r[0] - p[0])) /
      determinant;
    const m3 =
      ((c[1] - a[1]) * (q[0] - p[0]) - (b[1] - a[1]) * (r[0] - p[0])) /
      determinant;
    ctx.save();
    // Canvas antialiases each clip independently. Exact shared edges leave
    // transparent seams across hundreds of triangles (visible as a wire grid).
    // Extend the clip by a subpixel fringe; keep the texture transform exact.
    const center: XY = [(a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3];
    const expanded = [a, b, c].map(([x, y]): XY => {
      const length = Math.hypot(x - center[0], y - center[1]);
      return length
        ? [
            x + ((x - center[0]) * 0.7) / length,
            y + ((y - center[1]) * 0.7) / length,
          ]
        : [x, y];
    });
    ctx.beginPath();
    ctx.moveTo(...expanded[0]);
    ctx.lineTo(...expanded[1]);
    ctx.lineTo(...expanded[2]);
    ctx.closePath();
    ctx.clip();
    ctx.setTransform(
      m0,
      m1,
      m2,
      m3,
      a[0] - m0 * p[0] - m2 * p[1],
      a[1] - m1 * p[0] - m3 * p[1],
    );
    ctx.drawImage(image, 0, 0);
    ctx.restore();
  }
}
