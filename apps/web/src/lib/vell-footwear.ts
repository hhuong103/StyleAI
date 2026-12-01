import type { ShoppingTarget } from "./vell-shopping";

// Official H&M detail pages researched 2026-11-19. Similar styles, not exact SKUs.
const shoes = {
  menSneakers: ["Giày sneaker trắng nam", "en_gb", "1295306002"],
  menDress: ["Giày Derby đen nam", "en_us", "1238729002"],
  menSlippers: ["Dép đi trong nhà xám nam", "en_gb", "1072678001"],
  womenSneakers: ["Giày sneaker trắng nữ", "en_gb", "1207439001"],
  boots: ["Giày boots đen nữ", "en_us", "1300599001"],
  flats: ["Giày búp bê beige nữ", "en_in", "1219404021"],
  pumps: ["Giày cao gót đen nữ", "en_us", "1296724001"],
  sandals: ["Sandal cao gót ánh vàng nữ", "en_us", "1321312002"],
  slippers: ["Dép đi trong nhà beige nữ", "en_us", "1304163001"],
} as const;

export function footwearFor(lookId: string): ShoppingTarget {
  const parts = lookId.split("-");
  const atlas = parts.length === 2;
  const male = ["alex", "minh", "marcus", "male"].includes(parts[0]);
  const group = atlas ? parts[1] : lookId;
  let key: keyof typeof shoes;
  if (male)
    key =
      group === "sleep"
        ? "menSlippers"
        : ["formal", "party"].includes(group)
          ? "menDress"
          : "menSneakers";
  else
    key =
      group === "sleep" || group === "blue"
        ? "slippers"
        : group === "party"
          ? "sandals"
          : group === "sage" || group === "cream" || group === "grey"
            ? "flats"
            : group === "formal"
              ? atlas
                ? "pumps"
                : "boots"
              : ["denim", "street"].includes(group) && !atlas
                ? "boots"
                : group === "everyday"
                  ? "flats"
                  : "womenSneakers";
  const [name, market, code] = shoes[key];
  // Atlas cells use a 312x512 portrait viewport; Han images use full 2:3 frames.
  const left = atlas ? 0.3 : 0.36;
  const right = atlas ? 0.53 : 0.52;
  const footWidth = atlas ? 0.17 : 0.12;
  const top = !atlas && ["denim", "street"].includes(lookId) ? 0.88 : 0.935;
  const bottom = 0.995;
  const box = (x: number): [number, number][] => [
    [x, top],
    [x + footWidth, top],
    [x + footWidth + 0.01, bottom],
    [x - 0.01, bottom],
  ];
  return {
    id: `${lookId}-footwear`,
    name,
    retailer: "H&M",
    url: `https://www2.hm.com/${market}/productpage.${code}.html`,
    match: "SIMILAR",
    market: market === "en_gb" ? "Anh" : market === "en_in" ? "Ấn Độ" : "Mỹ",
    polygons: [box(left), box(right)],
    marker: [left + footWidth / 2, (top + bottom) / 2],
  };
}
