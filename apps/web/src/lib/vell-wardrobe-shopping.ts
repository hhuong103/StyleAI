import type { ShoppingTarget } from "./vell-shopping";

type Points = [number, number][];
// Coordinates for the 312x512 portrait viewports of the fixed model atlases.
// These editorial hit areas must not be used on arbitrary AI-generated results.
const shortTop: Points = [
  [40, 15],
  [60, 15],
  [72, 20],
  [76, 34],
  [66, 35],
  [65, 47],
  [35, 47],
  [34, 35],
  [24, 34],
  [28, 20],
];
const longTop: Points = [
  [40, 15],
  [60, 15],
  [72, 20],
  [79, 50],
  [70, 51],
  [65, 30],
  [65, 51],
  [35, 51],
  [35, 30],
  [30, 51],
  [21, 50],
  [28, 20],
];
const trousers: Points = [
  [35, 48],
  [65, 48],
  [67, 68],
  [64, 94],
  [53, 94],
  [50, 67],
  [47, 94],
  [36, 94],
  [33, 68],
];
const jacket: Points = [
  [40, 15],
  [46, 18],
  [46, 44],
  [35, 52],
  [35, 30],
  [30, 51],
  [21, 50],
  [28, 20],
  [40, 15],
  [60, 15],
  [72, 20],
  [79, 50],
  [70, 51],
  [65, 30],
  [65, 52],
  [54, 44],
  [54, 18],
];
const inner: Points = [
  [46, 18],
  [54, 18],
  [54, 44],
  [46, 44],
];
const dress: Points = [
  [40, 17],
  [60, 17],
  [64, 24],
  [60, 38],
  [67, 65],
  [70, 83],
  [30, 83],
  [33, 65],
  [40, 38],
  [36, 24],
];

export function wardrobeShopping(): Record<string, ShoppingTarget[]> {
  const result: Record<string, ShoppingTarget[]> = {};
  for (const slug of [
    "alex",
    "minh",
    "marcus",
    "male",
    "linh",
    "amara",
    "sofia",
  ]) {
    const female = ["linh", "amara", "sofia"].includes(slug);
    // Broader silhouettes retain their own hit-area widths, with the hands excluded.
    const scale =
      slug === "amara"
        ? 1.13
        : slug === "linh"
          ? 0.84
          : slug === "minh" || slug === "male"
            ? 0.9
            : 1;
    const target = (
      part: string,
      product: keyof typeof products,
      points: Points,
      marker: [number, number],
    ): ShoppingTarget => ({
      id: `${slug}-${part}`,
      ...products[product],
      match: "SIMILAR",
      polygons: [
        points.map(([x, y]) => [0.5 + (x / 100 - 0.5) * scale, y / 100]),
      ],
      marker: [0.5 + (marker[0] / 100 - 0.5) * scale, marker[1] / 100],
    });
    result[`${slug}-everyday`] = female
      ? [
          target("jeans", "jeans", trousers, [59, 65]),
          target("cardigan", "cardigan", jacket, [65, 28]),
          target("tee", "fTee", inner, [50, 28]),
        ]
      : [
          target("polo", "polo", shortTop, [59, 29]),
          target("chinos", "chinos", trousers, [59, 65]),
        ];
    result[`${slug}-athletic`] = [
      target("sport-top", female ? "fSport" : "mSport", shortTop, [59, 29]),
      target("joggers", female ? "fJoggers" : "mJoggers", trousers, [59, 65]),
    ];
    result[`${slug}-sleep`] = [
      target("sleep-top", female ? "fSleep" : "mSleep", longTop, [59, 29]),
      target(
        "sleep-bottom",
        female ? "fSleep" : "mSleep",
        trousers.map(([x, y]) => [x, Math.max(52, y)]),
        [59, 65],
      ),
    ];
    result[`${slug}-formal`] = [
      target("suit-bottom", female ? "fSuit" : "mSuit", trousers, [59, 68]),
      target("suit-jacket", female ? "fBlazer" : "mBlazer", longTop, [62, 29]),
    ];
    result[`${slug}-party`] = female
      ? [target("dress", "fDress", dress, [56, 45])]
      : [
          target("party-bottom", "mBlack", trousers, [59, 68]),
          target("velvet-jacket", "velvet", longTop, [62, 29]),
        ];
    result[`${slug}-street`] = [
      target("cargo", female ? "fCargo" : "mCargo", trousers, [59, 65]),
      target("bomber", female ? "fBomber" : "mBomber", jacket, [65, 28]),
      target("street-tee", female ? "fTee" : "mTee", inner, [50, 28]),
    ];
  }
  return result;
}

// Official retailer pages researched 2026-11-18; editorial SIMILAR matches.
const products = {
  polo: {
    name: "Men's navy polo shirt",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1209183003.html",
    market: "US",
  },
  chinos: {
    name: "Men's beige chinos",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1341415002.html",
    market: "US",
  },
  mSport: {
    name: "Men's grey sports top",
    retailer: "H&M",
    url: "https://www2.hm.com/en_ie/productpage.1290561002.html",
    market: "Ireland",
  },
  mJoggers: {
    name: "Men's navy joggers",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1310655001.html",
    market: "US",
  },
  mSleep: {
    name: "Men's blue pajamas",
    retailer: "H&M",
    url: "https://www2.hm.com/en_eur/productpage.1362744002.html",
    market: "Europe",
  },
  mBlazer: {
    name: "Men's grey suit jacket",
    retailer: "H&M",
    url: "https://www2.hm.com/en_eur/productpage.1308189001.html",
    market: "Europe",
  },
  mSuit: {
    name: "Men's grey suit trousers",
    retailer: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1262070009.html",
    market: "UK",
  },
  velvet: {
    name: "Men's burgundy velvet blazer",
    retailer: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1295803003.html",
    market: "UK",
  },
  mBlack: {
    name: "Men's black trousers",
    retailer: "H&M",
    url: "https://www2.hm.com/en_in/productpage.1262464001.html",
    market: "India",
  },
  mBomber: {
    name: "Men's brown bomber jacket",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1293696005.html",
    market: "US",
  },
  mCargo: {
    name: "Men's black cargo trousers",
    retailer: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1289493001.html",
    market: "UK",
  },
  mTee: {
    name: "Men's white T-shirt",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1258851001.html",
    market: "US",
  },
  cardigan: {
    name: "Women's camel cardigan",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1239431010.html",
    market: "US",
  },
  jeans: {
    name: "Women's blue jeans",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1303107005.html",
    market: "US",
  },
  fTee: {
    name: "Women's white T-shirt",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1264833001.html",
    market: "US",
  },
  fSport: {
    name: "Women's teal sports top",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1315699005.html",
    market: "US",
  },
  fJoggers: {
    name: "Women's black sports trousers",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1342177001.html",
    market: "US",
  },
  fSleep: {
    name: "Women's pink pajamas",
    retailer: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1314587003.html",
    market: "UK",
  },
  fBlazer: {
    name: "Women's grey blazer",
    retailer: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1298693001.html",
    market: "UK",
  },
  fSuit: {
    name: "Women's grey trousers",
    retailer: "H&M",
    url: "https://www2.hm.com/en_in/productpage.1176512012.html",
    market: "India",
  },
  fDress: {
    name: "Women's burgundy midi dress",
    retailer: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1368246001.html",
    market: "US",
  },
  fBomber: {
    name: "Women's black bomber jacket",
    retailer: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1323320001.html",
    market: "UK",
  },
  fCargo: {
    name: "Women's olive cargo trousers",
    retailer: "H&M",
    url: "https://www2.hm.com/en_in/productpage.1353278001.html",
    market: "India",
  },
} as const;
