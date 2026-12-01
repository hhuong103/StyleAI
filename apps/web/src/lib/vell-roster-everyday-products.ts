import type { ShoppingTarget } from "./vell-shopping";

type ProductLink = Pick<ShoppingTarget, "retailer" | "url" | "market">;

const hm = (sku: string, market = "Mỹ"): ProductLink => ({
  retailer: "H&M",
  market,
  url: `https://www2.hm.com/${market === "Anh" ? "en_gb" : market === "Ấn Độ" ? "en_in" : "en_us"}/productpage.${sku}.html`,
});
const aldo = (slug: string): ProductLink => ({
  retailer: "ALDO",
  market: "Mỹ",
  url: `https://www.aldoshoes.com/products/${slug}`,
});
const uniqlo = (sku: string, color: string): ProductLink => ({
  retailer: "UNIQLO",
  market: "Việt Nam",
  url: `https://www.uniqlo.com/vn/en/products/${sku}-000/00?colorDisplayCode=${color}`,
});

// Each set follows the listing order in rosterEverydayGarments.
const women: ProductLink[][] = [
  [hm("1253187003"), hm("1357269005", "Anh"), aldo("stessy2-0-black")],
  [hm("1232470002"), hm("1214614007"), hm("1219404021", "Ấn Độ")],
  [
    hm("1357525001"),
    hm("1211595003"),
    hm("1311348002"),
    hm("1219404021", "Ấn Độ"),
  ],
  [hm("1321048002"), hm("1211595003"), hm("1303107005"), aldo("hestia-white")],
  [
    hm("1269472001"),
    hm("1211595001"),
    hm("1276995001"),
    aldo("stessy2-0-black"),
  ],
];
const men: ProductLink[][] = [
  [uniqlo("E456630", "01"), hm("1239185003"), aldo("alejandro-black")],
  [hm("1287895006"), hm("1341415002"), aldo("alejandro-black")],
  [
    hm("1234637003"),
    hm("1209183003"),
    uniqlo("E487209", "32"),
    aldo("alejandro-black"),
  ],
  [
    hm("1265595002"),
    uniqlo("E422992", "00"),
    uniqlo("E471678", "69"),
    aldo("stepup-white"),
  ],
  [
    hm("1285754001"),
    uniqlo("E456630", "01"),
    hm("1232151001"),
    aldo("alejandro-black"),
  ],
];

export function everydayProduct(
  presentation: string | undefined,
  profile: number,
  index: number,
  age?: number | null,
) {
  if (profile === 2 && presentation === "MALE" && age === 27 && index === 0)
    return uniqlo("E484610", "69");
  return (presentation === "MALE" ? men : women)[profile]?.[index];
}
