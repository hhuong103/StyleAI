import type { RackProduct } from "@/lib/clothing-rack";

function collection(
  items: [string, string, string][],
  category: string,
): RackProduct[] {
  return items.map(([id, name, color]) => ({
    id: `hanging-${id}`,
    name,
    color,
    category,
    subcategory: category === "women" ? "WOMENS_JACKETS" : "CLOTHING",
    price: null,
    currency: "VND",
    frontImage: `/images/try-on/hanging/${id}.png`,
    leftImage: null,
    rightImage: null,
    arAsset: null,
    metadata: null,
    availableSizes: [],
    tryOnEnabled: false,
    source: "GENERATED",
    description:
      "Mẫu trang phục minh họa được tạo bằng AI. Chọn Thử đồ để thử trên ảnh của bạn.",
  }));
}

export const clothing = collection(
  [
    ["navy-puffer", "Summit Down Puffer", "Navy"],
    ["sage-overshirt", "Sage Utility Overshirt", "Sage"],
    ["ivory-knit", "Ivory Cable-knit Cardigan", "Ivory"],
    ["denim-jacket", "Indigo Denim Trucker", "Indigo"],
    ["rust-bomber", "Rust Suede Bomber", "Rust"],
    ["blue-shirt", "Blue Oxford Shirt", "Blue"],
  ],
  "clothing",
);

export const womensJackets = collection(
  [
    ["camel-trench", "Camel Belted Trench", "Camel"],
    ["rose-boucle", "Rose Bouclé Jacket", "Dusty rose"],
    ["black-biker", "Black Leather Biker", "Black"],
    ["cream-blazer", "Ivory Tailored Blazer", "Ivory"],
    ["olive-parka", "Olive Cinched Parka", "Olive"],
    ["lilac-puffer", "Lilac Cropped Puffer", "Lilac"],
  ],
  "women",
);
