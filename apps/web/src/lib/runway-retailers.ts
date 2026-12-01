import type { LookProduct } from "./runway";

// Official product pages researched 2026-11-19. Editorial similarity, not SKU identity.
export const runwayRetailers: Record<
  string,
  { brand: string; url: string; match: "SIMILAR"; researchedAt: string }
> = {
  "ivory-blouse": {
    brand: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1280837003.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "red-skirt": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1369660001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "white-sneakers": {
    brand: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1207439001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "sand-blazer": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1178826001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "ivory-knit": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1314570001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "cream-trousers": {
    brand: "H&M",
    url: "https://www2.hm.com/en_ie/productpage.1264853007.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "brown-loafers": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1260317003.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "green-overshirt": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1361348004.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "heavy-tee": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1258851001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "charcoal-cargo": {
    brand: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1289493001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "retro-sneakers": {
    brand: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1295306002.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "cropped-jacket": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1209691001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "navy-dress": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1310613001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "silver-sandals": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1332857003.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "cropped-denim-jacket": {
    brand: "H&M",
    url: "https://www2.hm.com/en_eur/productpage.1353705002.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "clean-white-tank": {
    brand: "UNIQLO",
    url: "https://www.uniqlo.com/us/en/products/E482195-000/00?colorDisplayCode=00",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "indigo-wide-jeans": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1303107005.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "silver-court-sneakers": {
    brand: "H&M",
    url: "https://www2.hm.com/en_sg/productpage.1312674003.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "burgundy-cardigan": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1306499001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "blue-oxford-shirt": {
    brand: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1013956003.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "charcoal-pleated-trousers": {
    brand: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1262070009.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "chunky-black-loafers": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1290735001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "chartreuse-track-jacket": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1243210033.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "black-performance-top": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1268229001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "flared-leggings": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1284358004.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "sculptural-runners": {
    brand: "H&M",
    url: "https://www2.hm.com/en_sg/productpage.1312674003.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "black-leather-bomber": {
    brand: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1323320001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "gray-fine-knit": {
    brand: "H&M",
    url: "https://www2.hm.com/en_gb/productpage.1286500002.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "black-volume-trousers": {
    brand: "H&M",
    url: "https://www2.hm.com/en_in/productpage.1262464001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
  "sleek-ankle-boots": {
    brand: "H&M",
    url: "https://www2.hm.com/en_us/productpage.1296622001.html",
    match: "SIMILAR",
    researchedAt: "2026-11-19",
  },
};

export function retailerFor(product: LookProduct) {
  return runwayRetailers[product.id] ?? null;
}
