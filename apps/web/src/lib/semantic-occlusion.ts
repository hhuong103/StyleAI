import type { Point } from "./pose-fit";

// The model labels are read from its embedded metadata, never assumed indexes.
export function foregroundAlpha(
  categories: Uint8Array,
  width: number,
  height: number,
  labels: string[],
  pose: Point[] | undefined,
) {
  const pixels = new Uint8ClampedArray(width * height * 4);
  const hair = labels.indexOf("hair"),
    face = labels.indexOf("face-skin"),
    skin = labels.indexOf("body-skin");
  const shoulder = pose
    ? Math.hypot(
        (pose[11].x - pose[12].x) * width,
        (pose[11].y - pose[12].y) * height,
      )
    : 0;
  const hands = pose
    ? [15, 16]
        .filter((i) => (pose[i]?.visibility ?? 0) > 0.65)
        .map((i) => ({
          x: pose[i].x * width,
          y: pose[i].y * height,
          r: shoulder * 0.17,
        }))
    : [];
  // Restore only actual skin pixels on forearms crossing the torso. Restoring
  // the whole clothes class would bring the original shirt back over the asset.
  const forearms = pose
    ? [
        [13, 15],
        [14, 16],
      ]
        .filter(
          ([a, b]) =>
            (pose[a]?.visibility ?? 0) > 0.65 &&
            (pose[b]?.visibility ?? 0) > 0.65,
        )
        .map(([a, b]) => [
          pose[a].x * width,
          pose[a].y * height,
          pose[b].x * width,
          pose[b].y * height,
        ])
    : [];
  const torsoLeft = pose
    ? Math.min(pose[11].x, pose[12].x, pose[23].x, pose[24].x) * width
    : 0;
  const torsoRight = pose
    ? Math.max(pose[11].x, pose[12].x, pose[23].x, pose[24].x) * width
    : 0;
  for (let i = 0; i < categories.length; i++) {
    const label = categories[i],
      x = i % width,
      y = Math.floor(i / width);
    const hand =
      label === skin && hands.some((p) => Math.hypot(x - p.x, y - p.y) < p.r);
    const arm =
      label === skin &&
      x >= torsoLeft &&
      x <= torsoRight &&
      forearms.some(([ax, ay, bx, by]) => {
        const length = (bx - ax) ** 2 + (by - ay) ** 2;
        const t = length
          ? Math.max(
              0,
              Math.min(
                1,
                ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / length,
              ),
            )
          : 0;
        return (
          Math.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)) <
          shoulder * 0.12
        );
      });
    if (label === hair || label === face || hand || arm)
      pixels[i * 4 + 3] = 255;
  }
  return pixels;
}
