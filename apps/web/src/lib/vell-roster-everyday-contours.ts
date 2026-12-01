import type { ShoppingTarget } from "./vell-shopping";

type Point = [number, number];
type Trace = Pick<ShoppingTarget, "polygons" | "marker">;
type Part = "top" | "outer" | "inner" | "bottom" | "shoes";
type Landmarks = [
  center: number,
  shoulderHalf: number,
  shoulderY: number,
  neckY: number,
  waistY: number,
  waistHalf: number,
  cuffY: number,
  cuffHalf: number,
  hipHalf: number,
  hemY: number,
  leftFoot: number,
  rightFoot: number,
  shoeHalf: number,
  toeY: number,
];

// Key points measured against each model's image on a 160 x 240 preview.
const landmarks: Record<string, Landmarks> = {
  "female-26": [79, 22, 44, 36, 92, 18, 92, 27, 23, 225, 70, 88, 6, 237],
  "female-27": [80, 27, 48, 37, 115, 23, 123, 32, 24, 225, 72, 85, 6, 237],
  "female-28": [79, 28, 48, 36, 121, 25, 100, 34, 24, 224, 66, 94, 8, 236],
  "female-30": [79, 27, 46, 36, 118, 24, 120, 32, 23, 227, 70, 86, 6, 238],
  "female-32": [79, 25, 49, 37, 89, 18, 102, 31, 24, 225, 72, 88, 6, 238],
  "female-35": [79, 25, 48, 37, 98, 19, 89, 30, 23, 226, 69, 86, 6, 237],
  "female-38": [79, 27, 47, 37, 116, 24, 118, 34, 25, 224, 71, 86, 6, 237],
  "female-42": [79, 28, 49, 37, 122, 25, 101, 34, 24, 221, 66, 92, 8, 234],
  "female-43": [79, 28, 47, 37, 120, 25, 121, 34, 23, 226, 71, 89, 6, 237],
  "male-25": [79, 27, 46, 35, 100, 21, 119, 31, 23, 218, 64, 92, 7, 233],
  "male-26": [80, 27, 47, 35, 107, 22, 113, 32, 24, 221, 64, 94, 8, 236],
  "male-27": [80, 29, 48, 36, 121, 25, 122, 36, 25, 222, 65, 93, 8, 236],
  "male-28": [79, 31, 49, 37, 124, 27, 124, 38, 26, 218, 63, 96, 8, 234],
  "male-29": [79, 29, 48, 36, 124, 25, 124, 34, 24, 224, 64, 93, 8, 238],
  "male-32": [79, 28, 48, 36, 111, 22, 119, 35, 24, 222, 64, 92, 8, 236],
  "male-35": [79, 28, 48, 37, 124, 25, 123, 35, 25, 222, 64, 92, 8, 237],
  "male-40": [80, 33, 48, 37, 127, 29, 127, 40, 28, 222, 57, 99, 9, 237],
  "male-43": [80, 30, 47, 36, 126, 25, 123, 37, 24, 224, 63, 94, 8, 238],
};

export function everydayContour(key: string, part: string): Trace | undefined {
  const points = landmarks[key];
  if (!points || !(part in outlines)) return;
  return outlines[part as Part](points);
}

function trace(marker: Point, ...paths: Point[][]): Trace {
  const normalize = ([x, y]: Point): Point => [x / 160, y / 240];
  return {
    marker: normalize(marker),
    polygons: paths.map((path) => path.map(normalize)),
  };
}

function upper([c, s, shoulder, neck, waist, w, cuff, arm]: Landmarks): Trace {
  const low = Math.max(waist + 2, cuff);
  return trace(
    [c - w * 0.7, shoulder + 15],
    [
      [c - 9, neck],
      [c, neck + 6],
      [c + 9, neck],
      [c + s - 4, shoulder - 2],
      [c + s, shoulder + 5],
      [c + arm, cuff - 5],
      [c + arm - 1, cuff],
      [c + arm - 7, cuff],
      [c + w, waist - 5],
      [c + w, waist],
      [c + w - 4, low - 2],
      [c - w + 4, low - 2],
      [c - w, waist],
      [c - w, waist - 5],
      [c - arm + 7, cuff],
      [c - arm + 1, cuff],
      [c - arm, cuff - 5],
      [c - s, shoulder + 5],
      [c - s + 4, shoulder - 2],
    ],
  );
}

const outlines: Record<Part, (points: Landmarks) => Trace> = {
  top: ([c, s, shoulder, neck, waist, w, cuff, arm]) =>
    trace(
      [c + 10, (shoulder + waist) / 2],
      [
        [c - 8, neck],
        [c, neck + 6],
        [c + 8, neck],
        [c + s - 4, shoulder - 2],
        [c + s, shoulder + 5],
        [c + arm, cuff - 2],
        [c + arm - 1, cuff],
        [c + arm - 6, cuff],
        [c + w, waist - 6],
        [c + w - 2, waist],
        [c, waist + 1],
        [c - w + 2, waist],
        [c - w, waist - 6],
        [c - arm + 6, cuff],
        [c - arm + 1, cuff],
        [c - arm, cuff - 2],
        [c - s, shoulder + 5],
        [c - s + 4, shoulder - 2],
      ],
    ),
  outer: upper,
  inner: ([c, , shoulder, neck, waist]) =>
    trace(
      [c, shoulder + 10],
      [
        [c - 8, neck + 5],
        [c + 8, neck + 5],
        [c + 7, shoulder + 13],
        [c + 4, Math.min(waist - 4, shoulder + 33)],
        [c - 4, Math.min(waist - 4, shoulder + 33)],
        [c - 7, shoulder + 13],
      ],
    ),
  bottom: ([c, , , , waist, w, , , hip, hem, l, r]) => {
    const crotch = waist + (hem - waist) * 0.29;
    return trace(
      [r, (hem + waist) / 2],
      [
        [c - w + 2, waist],
        [c + w - 2, waist],
        [c + hip, waist + 18],
        [c + hip - 1, crotch + 11],
        [r + 7, hem - 3],
        [r + 5, hem],
        [r - 6, hem],
        [r - 8, hem - 3],
        [c, crotch],
        [l + 7, hem - 3],
        [l + 6, hem],
        [l - 6, hem],
        [l - 8, hem - 3],
        [c - hip + 1, crotch + 11],
        [c - hip, waist + 18],
      ],
    );
  },
  shoes: ([, , , , , , , , , hem, l, r, w, y]) => {
    const shoe = (x: number): Point[] => [
      [x - w * 0.7, hem],
      [x + w * 0.7, hem],
      [x + w, y - 4],
      [x + w * 0.8, y - 1],
      [x + w * 0.4, y],
      [x - w * 0.5, y],
      [x - w, y - 3],
      [x - w, y - 6],
    ];
    return trace([r, y - 4], shoe(l), shoe(r));
  },
};
