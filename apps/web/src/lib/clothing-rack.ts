import type { Product } from "./types";

export type GarmentSlot = "top" | "bottom" | "outerwear" | "dress" | "shoes";
export type GarmentMetadata = {
  landmarks?: Record<string, [number, number]>;
  slot: GarmentSlot;
  x: number;
  y: number;
  width: number;
  anchorX: number;
  anchorY: number;
  zIndex: number;
};
export type RackAssets = {
  frontImage?: string | null;
  leftImage?: string | null;
  rightImage?: string | null;
  arAsset?: string | null;
  metadata?: GarmentMetadata | null;
  tryOnEnabled?: boolean;
};
export type CatalogRackProduct = Product & { rack_assets?: RackAssets };
export type RackProduct = {
  id: string;
  name: string;
  category: string;
  subcategory: string;
  color: string;
  price: number | null;
  currency: "VND";
  frontImage: string | null;
  leftImage: string | null;
  rightImage: string | null;
  arAsset: string | null;
  metadata: GarmentMetadata | null;
  availableSizes: string[];
  tryOnEnabled: boolean;
  description: string;
  source: Product["price_source"] | "GENERATED" | "RETAILER";
};

export const rackCategories = [
  { id: "all", label: "All garments", codes: [] },
  {
    id: "t-shirts",
    label: "T-shirts",
    codes: ["T_SHIRT", "OVERSIZED_TEE", "POLO", "LOUNGE_TOP"],
  },
  { id: "shirts", label: "Shirts", codes: ["SHIRT", "BLOUSE"] },
  {
    id: "sweaters",
    label: "Sweaters",
    codes: ["SWEATER", "SWEATSHIRT", "KNITWEAR"],
  },
  { id: "hoodies", label: "Hoodies", codes: ["HOODIE"] },
  {
    id: "jackets",
    label: "Jackets",
    codes: ["JACKET", "DENIM_JACKET", "LIGHT_JACKET"],
  },
  { id: "cardigans", label: "Cardigans", codes: ["CARDIGAN"] },
  {
    id: "outerwear",
    label: "Outerwear",
    codes: ["OUTERWEAR", "BLAZER", "COAT", "PUFFER"],
  },
  {
    id: "pants",
    label: "Pants",
    codes: [
      "PANTS",
      "JEANS",
      "TROUSERS",
      "WIDE_LEG_PANTS",
      "CARGO",
      "JOGGERS",
      "LOUNGE_PANTS",
    ],
  },
  { id: "shorts", label: "Shorts", codes: ["SHORTS"] },
  { id: "skirts", label: "Skirts", codes: ["SKIRT"] },
  { id: "dresses", label: "Dresses", codes: ["DRESS"] },
];

export function toRackProduct(product: CatalogRackProduct): RackProduct {
  const assets = product.rack_assets;
  return {
    id: product.id,
    name: product.name,
    category:
      rackCategories.find((c) => c.codes.includes(product.category))?.id ??
      product.category,
    subcategory: product.category,
    color: product.color,
    price: product.price_vnd,
    currency: "VND",
    frontImage: assets?.frontImage || product.image?.url || null,
    leftImage: assets?.leftImage || null,
    rightImage: assets?.rightImage || null,
    arAsset: assets?.arAsset || null,
    metadata: assets?.metadata || null,
    availableSizes: product.variants
      .filter((v) => v.active && v.available)
      .map((v) => v.size_code),
    tryOnEnabled: Boolean(
      product.available &&
        assets?.tryOnEnabled &&
        assets.arAsset &&
        assets.metadata,
    ),
    description: product.description,
    source: product.price_source,
  };
}

export type TryOnSelection = {
  productId: string;
  name: string;
  arAsset: string;
  metadata: GarmentMetadata;
};
export type Outfit = Partial<Record<GarmentSlot, TryOnSelection>>;

// Shared integration boundary: a future pose-tracking renderer consumes this same
// product ID, verified asset and alignment metadata without touching the rack.
export interface TryOnEngine {
  mode: "manual-2d" | "realtime";
  apply: (selection: TryOnSelection) => void;
  remove: (slot: GarmentSlot) => void;
}

export function selectForTryOn(product: RackProduct): TryOnSelection | null {
  if (!product.tryOnEnabled || !product.arAsset || !product.metadata)
    return null;
  return {
    productId: product.id,
    name: product.name,
    arAsset: product.arAsset,
    metadata: product.metadata,
  };
}

export function updateOutfit(
  outfit: Outfit,
  selection: TryOnSelection,
): Outfit {
  const next = { ...outfit };
  const slot = selection.metadata.slot;
  if (slot === "dress") {
    delete next.top;
    delete next.bottom;
  }
  if (slot === "top" || slot === "bottom") delete next.dress;
  next[slot] = selection;
  return next;
}

export function relativeOffset(index: number, selected: number, count: number) {
  const half = Math.floor(count / 2);
  return ((index - selected + half + count) % count) - half;
}

export function rackPrice(product: RackProduct) {
  if (product.price === null) return "AR asset · Not for sale";
  return new Intl.NumberFormat("vi-VN", {
    style: "currency",
    currency: product.currency,
  }).format(product.price);
}
