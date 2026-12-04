import * as THREE from "three";

/** Original, unitless sewing-pattern pilot. X is shoulder-span units;
 * Y runs from shoulder line to hem. Not a scan of the catalogue PNG. */
export function createPilotShirt() {
  const outline = [
    [-0.18, -0.14],
    [-0.5, 0.04],
    [-0.88, 0.3],
    [-0.73, 0.52],
    [-0.5, 0.35],
    [-0.48, 0.9],
    [0.48, 0.9],
    [0.5, 0.35],
    [0.73, 0.52],
    [0.88, 0.3],
    [0.5, 0.04],
    [0.18, -0.14],
    [0.14, -0.06],
    [0.07, -0.015],
    [0, 0],
    [-0.07, -0.015],
    [-0.14, -0.06],
  ].map(([x, y]) => new THREE.Vector2(x, y));
  // Shoulder, underarm and side seams. Neck, cuffs and hem remain open.
  const seams = [0, 1, 3, 4, 6, 7, 9, 10];
  const coords = outline.map((p) => p.clone());
  let faces = THREE.ShapeUtils.triangulateShape(outline, []);
  for (let pass = 0; pass < 4; pass++) {
    const cache = new Map<string, number>();
    const middle = (a: number, b: number) => {
      const key = a < b ? `${a}:${b}` : `${b}:${a}`;
      const known = cache.get(key);
      if (known !== undefined) return known;
      const id = coords.length;
      coords.push(coords[a].clone().lerp(coords[b], 0.5));
      cache.set(key, id);
      return id;
    };
    faces = faces.flatMap(([a, b, c]) => {
      const ab = middle(a, b),
        bc = middle(b, c),
        ca = middle(c, a);
      return [
        [a, ab, ca],
        [ab, b, bc],
        [ca, bc, c],
        [ab, bc, ca],
      ];
    });
  }
  const segmentDistance = (
    p: THREE.Vector2,
    a: THREE.Vector2,
    b: THREE.Vector2,
  ) => {
    const ab = b.clone().sub(a);
    return p.distanceTo(
      a
        .clone()
        .addScaledVector(
          ab,
          THREE.MathUtils.clamp(p.clone().sub(a).dot(ab) / ab.lengthSq(), 0, 1),
        ),
    );
  };
  const positions: number[] = [],
    uv: number[] = [],
    indices: number[] = [],
    lookup = new Map<string, number>();
  const maps = [1, -1].map((side) =>
    coords.map((p) => {
      const seamDistance = Math.min(
        ...seams.map((i) =>
          segmentDistance(p, outline[i], outline[(i + 1) % outline.length]),
        ),
      );
      const thickness =
        (Math.abs(p.x) > 0.5 ? 0.12 : 0.21) *
        Math.sin((Math.min(1, seamDistance / 0.3) * Math.PI) / 2) *
        (Math.abs(p.x) < 0.5 ? Math.sqrt(1 - (p.x / 0.58) ** 2) : 1);
      const z = side * thickness;
      const key = `${p.x.toFixed(7)}:${p.y.toFixed(7)}:${z.toFixed(7).replace("-0.0000000", "0.0000000")}`;
      let id = lookup.get(key);
      if (id === undefined) {
        id = positions.length / 3;
        positions.push(p.x, p.y, z);
        uv.push((p.x + 0.9) / 1.8, p.y);
        lookup.set(key, id);
      }
      return id;
    }),
  );
  faces.forEach(([a, b, c]) => {
    indices.push(
      maps[0][a],
      maps[0][b],
      maps[0][c],
      maps[1][c],
      maps[1][b],
      maps[1][a],
    );
  });
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute(
    "position",
    new THREE.Float32BufferAttribute(positions, 3),
  );
  geometry.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}
