import type { ShoppingTarget } from "./vell-shopping";
import { everydayContour } from "./vell-roster-everyday-contours";
import { everydayProduct } from "./vell-roster-everyday-products";

const baseOutfits = [
  ["Ivory shirt", "Charcoal trousers"],
  ["Slate knit top", "Beige tailored trousers"],
  ["Navy jacket", "Ivory top", "Cream trousers"],
  ["Sage overshirt", "White top", "Dark jeans"],
  ["Sand blazer", "Inner top", "Black trousers"],
];

const rosterAges = {
  FEMALE: [25, 26, 27, 28, 30, 32, 35, 38, 42, 43],
  MALE: [25, 26, 27, 28, 29, 30, 32, 35, 40, 43],
};

function searchTerm(garment: string) {
  return garment
    .replace(
      /^(?:forest green|silver grey|dark brown|deep teal|ink-blue|dusty rose|powder-blue|light grey|teal|plum|cobalt|ochre|rust|burgundy|slate|navy|olive|lavender|espresso|sapphire|sand|brick|petrol|aubergine|charcoal|sage|white|ivory|cream|black|brown|red|blue|green|tan|grey|pink)\s+/i,
      "",
    )
    .replace(/\s+worn open$/i, "");
}

function everydayProfile(
  presentation: string | undefined,
  age: number | null | undefined,
) {
  if (age == null || (presentation !== "FEMALE" && presentation !== "MALE"))
    return -1;
  const index = rosterAges[presentation].indexOf(age);
  return index < 0 ? -1 : index % baseOutfits.length;
}

export function rosterEverydayGarments(
  presentation: string,
  age: number | null,
) {
  const profile = everydayProfile(presentation, age);
  if (profile < 0) return [];
  const layers = [...baseOutfits[profile]];
  if (presentation === "MALE" && profile === 2) layers[1] = "Navy inner top";
  if (profile === 4)
    layers[1] =
      presentation === "MALE" ? "White dress shirt" : "Black inner top";
  return [...layers, "Closed-toe shoes"];
}

export function rosterRetailSearch(
  garment: string,
  category: string[],
  presentation?: string,
) {
  const athletic = category.includes("athletic");
  const nike =
    athletic &&
    /\b(shoes|sneakers|joggers|jacket|leggings|cap|hat|visor|polo|top|tee|trousers|windbreaker)\b/i.test(
      garment,
    );
  if (nike) {
    const url = new URL("https://www.nike.com/w");
    url.searchParams.set("q", searchTerm(garment));
    return { retailer: "Nike", url: url.href };
  }
  const group = presentation === "MALE" ? "mens" : "womens";
  const footwear = [
    [/\bloafers\b/i, "loafers"],
    [/\bboots\b/i, "boots"],
    [/\bsneakers\b/i, "sneakers"],
    [/\bsandals\b/i, "sandals"],
  ] as const;
  const collection = footwear.find(([pattern]) => pattern.test(garment))?.[1];
  if (collection)
    return {
      retailer: "ALDO",
      url: `https://www.aldoshoes.com/collections/${group}-${collection}`,
    };
  if (
    /\b(heels|pumps|slingbacks|flats|derby|oxfords?|monk strap|dress shoes)\b/i.test(
      garment,
    )
  ) {
    const dressCollection =
      group === "mens"
        ? "mens-dress-shoes"
        : /\bflats\b/i.test(garment)
          ? "womens-flats"
          : "womens-heels";
    return {
      retailer: "ALDO",
      url: `https://www.aldoshoes.com/collections/${dressCollection}`,
    };
  }
  if (/\b(bag|handbag|clutch|satchel|briefcase)\b/i.test(garment))
    return {
      retailer: "ALDO",
      url: `https://www.aldoshoes.com/collections/${group === "mens" ? "mens-bags-and-wallets" : "womens-handbags"}`,
    };
  if (/\b(earrings|bracelet)\b/i.test(garment))
    return {
      retailer: "ALDO",
      url: "https://www.aldoshoes.com/collections/womens-accessories",
    };
  const url = new URL("https://www.gap.com/browse/search.do");
  url.searchParams.set("searchText", searchTerm(garment));
  return { retailer: "Gap", url: url.href };
}

// Editorial hit areas in normalized coordinates for the front-facing roster.
// Accessories use smaller regions so they do not cover the underlying clothes.
const regions = {
  outer: [0.29, 0.17, 0.71, 0.49, 0.36, 0.28],
  inner: [0.43, 0.17, 0.57, 0.46, 0.51, 0.33],
  top: [0.31, 0.17, 0.69, 0.48, 0.58, 0.29],
  bottom: [0.31, 0.47, 0.69, 0.94, 0.58, 0.68],
  wideBottom: [0.3, 0.45, 0.7, 0.92, 0.58, 0.68],
  skirt: [0.31, 0.44, 0.69, 0.84, 0.58, 0.63],
  pencilSkirt: [0.36, 0.44, 0.64, 0.78, 0.57, 0.61],
  dress: [0.32, 0.22, 0.68, 0.88, 0.52, 0.62],
  longOuter: [0.28, 0.17, 0.72, 0.82, 0.36, 0.35],
  shoes: [0.3, 0.92, 0.7, 1, 0.56, 0.96],
  bag: [0.6, 0.43, 0.76, 0.65, 0.68, 0.55],
  headwear: [0.38, 0.004, 0.62, 0.125, 0.5, 0.055],
  earrings: [0.53, 0.1, 0.62, 0.18, 0.57, 0.14],
  neckwear: [0.46, 0.16, 0.52, 0.39, 0.48, 0.23],
  pocket: [0.54, 0.21, 0.61, 0.29, 0.57, 0.25],
  wrist: [0.25, 0.43, 0.36, 0.55, 0.3, 0.49],
} as const;

function garmentRegion(name: string, layered: boolean): keyof typeof regions {
  if (/\b(crossbody|bag|handbag|clutch|satchel|briefcase)\b/i.test(name))
    return "bag";
  if (/\b(cap|beanie|visor|hat|fedora|beret|headband)\b/i.test(name))
    return "headwear";
  if (/\bearrings?\b/i.test(name)) return "earrings";
  if (/\btie\b/i.test(name)) return "neckwear";
  if (/\bpocket square\b/i.test(name)) return "pocket";
  if (/\b(watch|bracelet)\b/i.test(name)) return "wrist";
  if (
    /\b(shoes|sneakers|runners|loafers|boots|sandals|heels|pumps|slingbacks|flats|oxfords?|derbies|slippers)\b/i.test(
      name,
    )
  )
    return "shoes";
  if (/\bpencil skirt\b/i.test(name)) return "pencilSkirt";
  if (/\bskirt\b/i.test(name)) return "skirt";
  if (/\bwide-leg\b/i.test(name)) return "wideBottom";
  if (
    /\b(trousers|jeans|joggers|pants|leggings|skirt|skort)\b|\bdenim$/i.test(
      name,
    )
  )
    return "bottom";
  if (/\b(robe|long cardigan|longline jacket)\b/i.test(name))
    return "longOuter";
  if (
    /\b(jacket|blazer|bomber|windbreaker|overshirt|cardigan|robe|shawl|bolero|shell|vest)\b/i.test(
      name,
    )
  )
    return "outer";
  if (/\bdress\b/i.test(name) && !/\bdress shirt\b/i.test(name)) return "dress";
  return layered ? "inner" : "top";
}

export function rosterShoppingTargets(
  lookId: string,
  garments: string[],
  categories: string[],
  presentation?: string,
  age?: number | null,
): ShoppingTarget[] {
  const maiEveryday =
    lookId.startsWith("model-") && presentation === "FEMALE" && age === 25;
  const huyEveryday =
    lookId.startsWith("model-") && presentation === "MALE" && age === 30;
  const profile = lookId.startsWith("model-")
    ? everydayProfile(presentation, age)
    : -1;
  const layered = garments.some(
    (name) => garmentRegion(name, false) === "outer",
  );
  return garments
    .map((name, index) => ({
      name,
      index,
      region: garmentRegion(name, layered),
    }))
    .sort(
      (a, b) =>
        Object.keys(regions).indexOf(a.region) -
        Object.keys(regions).indexOf(b.region),
    )
    .map(({ name, index, region }) => {
      const [left, top, right, bottom, x, y] = regions[region];
      const contour = genericContours[region];
      const traced =
        (maiEveryday
          ? maiEverydayContours
          : huyEveryday
            ? huyEverydayContours
            : undefined)?.[region] ??
        (profile >= 0
          ? everydayContour(`${presentation?.toLowerCase()}-${age}`, region)
          : undefined);
      const product =
        (maiEveryday
          ? maiEverydayProducts
          : huyEveryday
            ? huyEverydayProducts
            : undefined)?.[region] ??
        everydayProduct(presentation, profile, index, age);
      return {
        id: `${lookId}-garment-${index}`,
        name,
        ...(product ?? rosterRetailSearch(name, categories, presentation)),
        match: "SIMILAR",
        polygons: traced?.polygons ?? contour,
        marker: traced?.marker ?? [x, y],
      };
    });
}

// Detailed normalized contours for the consistently framed 1024 × 1536 roster
// images. Multi-part garments keep sleeves, trouser legs and paired shoes under
// one product link without drawing across uncovered body areas.
const genericContours: Record<keyof typeof regions, [number, number][][]> = {
  outer: [
    [
      [0.43, 0.17],
      [0.37, 0.18],
      [0.32, 0.22],
      [0.29, 0.39],
      [0.3, 0.48],
      [0.36, 0.48],
      [0.39, 0.3],
      [0.4, 0.47],
      [0.46, 0.5],
      [0.54, 0.5],
      [0.6, 0.47],
      [0.61, 0.3],
      [0.64, 0.48],
      [0.7, 0.48],
      [0.71, 0.39],
      [0.68, 0.22],
      [0.63, 0.18],
      [0.57, 0.17],
      [0.54, 0.21],
      [0.46, 0.21],
    ],
  ],
  inner: [
    [
      [0.45, 0.18],
      [0.55, 0.18],
      [0.57, 0.43],
      [0.43, 0.43],
    ],
  ],
  top: [
    [
      [0.43, 0.17],
      [0.37, 0.19],
      [0.32, 0.23],
      [0.29, 0.46],
      [0.35, 0.48],
      [0.39, 0.3],
      [0.4, 0.47],
      [0.6, 0.47],
      [0.61, 0.3],
      [0.65, 0.48],
      [0.71, 0.46],
      [0.68, 0.23],
      [0.63, 0.19],
      [0.57, 0.17],
      [0.54, 0.21],
      [0.46, 0.21],
    ],
  ],
  bottom: [
    [
      [0.37, 0.45],
      [0.63, 0.45],
      [0.66, 0.57],
      [0.61, 0.91],
      [0.52, 0.91],
      [0.5, 0.63],
      [0.48, 0.91],
      [0.39, 0.91],
      [0.34, 0.57],
    ],
  ],
  wideBottom: [
    [
      [0.36, 0.45],
      [0.64, 0.45],
      [0.68, 0.58],
      [0.68, 0.91],
      [0.51, 0.91],
      [0.5, 0.64],
      [0.49, 0.91],
      [0.32, 0.91],
      [0.32, 0.58],
    ],
  ],
  skirt: [
    [
      [0.37, 0.44],
      [0.63, 0.44],
      [0.67, 0.57],
      [0.72, 0.83],
      [0.28, 0.83],
      [0.33, 0.57],
    ],
  ],
  pencilSkirt: [
    [
      [0.38, 0.44],
      [0.62, 0.44],
      [0.64, 0.57],
      [0.61, 0.78],
      [0.39, 0.78],
      [0.36, 0.57],
    ],
  ],
  dress: [
    [
      [0.43, 0.18],
      [0.37, 0.2],
      [0.32, 0.25],
      [0.37, 0.46],
      [0.29, 0.88],
      [0.71, 0.88],
      [0.63, 0.46],
      [0.68, 0.25],
      [0.63, 0.2],
      [0.57, 0.18],
      [0.54, 0.22],
      [0.46, 0.22],
    ],
  ],
  longOuter: [
    [
      [0.43, 0.17],
      [0.37, 0.18],
      [0.31, 0.23],
      [0.28, 0.46],
      [0.34, 0.49],
      [0.38, 0.31],
      [0.35, 0.8],
      [0.48, 0.81],
      [0.5, 0.48],
      [0.52, 0.81],
      [0.65, 0.8],
      [0.62, 0.31],
      [0.66, 0.49],
      [0.72, 0.46],
      [0.69, 0.23],
      [0.63, 0.18],
      [0.57, 0.17],
      [0.54, 0.21],
      [0.46, 0.21],
    ],
  ],
  shoes: [
    [
      [0.36, 0.9],
      [0.48, 0.9],
      [0.49, 0.985],
      [0.35, 0.985],
    ],
    [
      [0.52, 0.9],
      [0.64, 0.9],
      [0.65, 0.985],
      [0.51, 0.985],
    ],
  ],
  bag: [
    [
      [0.59, 0.42],
      [0.72, 0.43],
      [0.77, 0.53],
      [0.73, 0.66],
      [0.59, 0.64],
    ],
  ],
  headwear: [
    [
      [0.42, 0.012],
      [0.47, 0.004],
      [0.55, 0.008],
      [0.6, 0.035],
      [0.61, 0.07],
      [0.58, 0.09],
      [0.53, 0.11],
      [0.43, 0.095],
      [0.39, 0.065],
    ],
  ],
  earrings: [
    [
      [0.39, 0.105],
      [0.44, 0.105],
      [0.44, 0.18],
      [0.39, 0.18],
    ],
    [
      [0.56, 0.105],
      [0.61, 0.105],
      [0.61, 0.18],
      [0.56, 0.18],
    ],
  ],
  neckwear: [
    [
      [0.46, 0.17],
      [0.54, 0.17],
      [0.53, 0.38],
      [0.47, 0.38],
    ],
  ],
  pocket: [
    [
      [0.53, 0.21],
      [0.62, 0.21],
      [0.61, 0.3],
      [0.54, 0.29],
    ],
  ],
  wrist: [
    [
      [0.27, 0.43],
      [0.36, 0.43],
      [0.36, 0.55],
      [0.27, 0.55],
    ],
    [
      [0.64, 0.43],
      [0.73, 0.43],
      [0.73, 0.55],
      [0.64, 0.55],
    ],
  ],
};

const huyEverydayProducts: Partial<
  Record<
    keyof typeof regions,
    Pick<ShoppingTarget, "retailer" | "url" | "market">
  >
> = {
  top: {
    retailer: "UNIQLO",
    market: "Việt Nam",
    url: "https://www.uniqlo.com/vn/en/products/E456630-000/00?colorDisplayCode=01",
  },
  bottom: {
    retailer: "H&M",
    market: "Mỹ",
    url: "https://www2.hm.com/en_us/productpage.1239185003.html",
  },
  shoes: {
    retailer: "ALDO",
    market: "Mỹ",
    url: "https://www.aldoshoes.com/products/alejandro-black",
  },
};

// Trace points in the original Huy Tran 1024 × 1536 image.
function huyContour(
  marker: [number, number],
  ...paths: [number, number][][]
): Pick<ShoppingTarget, "polygons" | "marker"> {
  const normalize = ([x, y]: [number, number]): [number, number] => [
    x / 1024,
    y / 1536,
  ];
  return {
    marker: normalize(marker),
    polygons: paths.map((path) => path.map(normalize)),
  };
}

const huyEverydayContours: Partial<
  Record<keyof typeof regions, Pick<ShoppingTarget, "polygons" | "marker">>
> = {
  top: huyContour(
    [530, 443],
    [
      [453, 218],
      [467, 255],
      [504, 298],
      [539, 257],
      [551, 215],
      [574, 245],
      [626, 271],
      [664, 292],
      [684, 320],
      [701, 378],
      [711, 477],
      [724, 560],
      [732, 643],
      [718, 703],
      [716, 751],
      [663, 743],
      [663, 697],
      [652, 658],
      [638, 610],
      [569, 620],
      [502, 625],
      [426, 620],
      [374, 606],
      [350, 657],
      [337, 698],
      [335, 746],
      [284, 750],
      [279, 698],
      [269, 650],
      [275, 580],
      [290, 490],
      [300, 398],
      [314, 331],
      [337, 295],
      [373, 274],
      [433, 248],
    ],
  ),
  bottom: huyContour(
    [579, 1050],
    [
      [375, 607],
      [431, 618],
      [501, 625],
      [576, 618],
      [634, 607],
      [650, 686],
      [654, 761],
      [642, 867],
      [646, 1000],
      [639, 1163],
      [630, 1322],
      [617, 1396],
      [552, 1399],
      [542, 1326],
      [534, 1195],
      [525, 1059],
      [507, 943],
      [494, 840],
      [477, 941],
      [464, 1066],
      [455, 1198],
      [453, 1320],
      [446, 1397],
      [382, 1400],
      [368, 1341],
      [353, 1260],
      [353, 1158],
      [353, 1038],
      [352, 900],
      [348, 803],
      [349, 730],
      [359, 662],
    ],
  ),
  shoes: huyContour(
    [605, 1485],
    [
      [384, 1398],
      [443, 1398],
      [450, 1420],
      [442, 1461],
      [438, 1492],
      [424, 1503],
      [386, 1510],
      [366, 1506],
      [353, 1495],
      [352, 1479],
      [367, 1448],
    ],
    [
      [554, 1398],
      [615, 1400],
      [629, 1440],
      [643, 1476],
      [646, 1494],
      [633, 1507],
      [609, 1512],
      [581, 1507],
      [563, 1497],
      [558, 1470],
      [550, 1440],
    ],
  ),
};

// Hand-traced against the original 1024 × 1536 asset.
const maiEverydayProducts: Partial<
  Record<
    keyof typeof regions,
    Pick<ShoppingTarget, "retailer" | "url" | "market">
  >
> = {
  top: {
    retailer: "H&M",
    market: "Mỹ",
    url: "https://www2.hm.com/en_us/productpage.1253187003.html",
  },
  bottom: {
    retailer: "H&M",
    market: "Anh",
    url: "https://www2.hm.com/en_gb/productpage.1357269005.html",
  },
  shoes: {
    retailer: "ALDO",
    market: "Mỹ",
    url: "https://www.aldoshoes.com/products/stessy2-0-black",
  },
};

const maiEverydayContours: Partial<
  Record<keyof typeof regions, Pick<ShoppingTarget, "polygons" | "marker">>
> = {
  top: {
    polygons: [
      [
        [0.449, 0.167],
        [0.477, 0.184],
        [0.498, 0.21],
        [0.531, 0.184],
        [0.546, 0.153],
        [0.567, 0.174],
        [0.632, 0.186],
        [0.654, 0.204],
        [0.665, 0.282],
        [0.692, 0.416],
        [0.69, 0.446],
        [0.692, 0.487],
        [0.65, 0.487],
        [0.643, 0.453],
        [0.627, 0.433],
        [0.601, 0.351],
        [0.574, 0.355],
        [0.504, 0.36],
        [0.45, 0.357],
        [0.393, 0.35],
        [0.356, 0.435],
        [0.338, 0.454],
        [0.33, 0.487],
        [0.291, 0.487],
        [0.295, 0.446],
        [0.288, 0.429],
        [0.298, 0.384],
        [0.323, 0.283],
        [0.336, 0.21],
        [0.349, 0.189],
        [0.39, 0.176],
      ],
    ],
    marker: [0.55, 0.278],
  },
  bottom: {
    polygons: [
      [
        [0.393, 0.351],
        [0.458, 0.357],
        [0.508, 0.361],
        [0.589, 0.351],
        [0.607, 0.365],
        [0.639, 0.424],
        [0.641, 0.488],
        [0.629, 0.619],
        [0.625, 0.76],
        [0.631, 0.908],
        [0.61, 0.92],
        [0.571, 0.927],
        [0.519, 0.923],
        [0.505, 0.895],
        [0.499, 0.728],
        [0.491, 0.478],
        [0.486, 0.615],
        [0.482, 0.825],
        [0.486, 0.903],
        [0.473, 0.922],
        [0.416, 0.928],
        [0.356, 0.912],
        [0.356, 0.88],
        [0.365, 0.747],
        [0.355, 0.607],
        [0.344, 0.476],
        [0.352, 0.433],
        [0.371, 0.385],
      ],
    ],
    marker: [0.57, 0.64],
  },
  shoes: {
    polygons: [
      [
        [0.408, 0.947],
        [0.422, 0.958],
        [0.451, 0.96],
        [0.467, 0.952],
        [0.472, 0.969],
        [0.467, 0.979],
        [0.451, 0.988],
        [0.436, 0.99],
        [0.418, 0.983],
        [0.405, 0.972],
      ],
      [
        [0.516, 0.95],
        [0.53, 0.958],
        [0.557, 0.96],
        [0.576, 0.952],
        [0.584, 0.965],
        [0.578, 0.979],
        [0.562, 0.988],
        [0.545, 0.99],
        [0.527, 0.983],
        [0.515, 0.972],
      ],
    ],
    marker: [0.548, 0.974],
  },
};
