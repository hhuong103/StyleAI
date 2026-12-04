export type Point = { x: number; y: number; z?: number; visibility?: number };

export function reliablePoint(
  p: Point | undefined,
  threshold = 0.5,
): p is Point {
  return (
    !!p &&
    Number.isFinite(p.x) &&
    Number.isFinite(p.y) &&
    Number.isFinite(p.z ?? 0) &&
    (p.visibility ?? 0) >= threshold &&
    p.x >= 0 &&
    p.x <= 1 &&
    p.y >= 0 &&
    p.y <= 1
  );
}
export type FitAnchors = Record<string, [number, number]>;
// Coordinates use the unmirrored video. Mirror the entire composite only once.
export function fitGarment(
  pose: Point[],
  anchors: FitAnchors,
  slot: string,
  w: number,
  h: number,
) {
  const ids =
    slot === "bottom"
      ? [24, 23, 28, 27]
      : slot === "dress"
        ? [12, 11, 26, 25]
        : [12, 11, 24, 23];
  if (
    ids.some(
      (i) =>
        !pose[i] ||
        (pose[i].visibility ?? 0) < 0.65 ||
        pose[i].x < 0 ||
        pose[i].x > 1 ||
        pose[i].y < 0 ||
        pose[i].y > 1,
    )
  )
    return null;
  const left =
    anchors[slot === "bottom" ? "imageLeftHip" : "imageLeftShoulder"];
  const right =
    anchors[slot === "bottom" ? "imageRightHip" : "imageRightShoulder"];
  const hem = anchors[slot === "bottom" ? "imageLeftAnkle" : "imageLeftHem"];
  if (!left || !right || !hem) return null;
  const a = { x: pose[ids[0]].x * w, y: pose[ids[0]].y * h },
    b = { x: pose[ids[1]].x * w, y: pose[ids[1]].y * h };
  const bottom = {
    x: ((pose[ids[2]].x + pose[ids[3]].x) * w) / 2,
    y: ((pose[ids[2]].y + pose[ids[3]].y) * h) / 2,
  };
  const center = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  const span = Math.hypot(b.x - a.x, b.y - a.y);
  if (span < w * 0.06 || bottom.y - center.y < h * 0.08) return null;
  const sx = (b.x - a.x) / (right[0] - left[0]),
    sy = (b.y - a.y) / (right[0] - left[0]);
  const vx = (bottom.x - center.x) / (hem[1] - left[1]),
    vy = (bottom.y - center.y) / (hem[1] - left[1]);
  return [
    sx,
    sy,
    vx,
    vy,
    center.x - sx * 0.5 - vx * left[1],
    center.y - sy * 0.5 - vy * left[1],
  ];
}
