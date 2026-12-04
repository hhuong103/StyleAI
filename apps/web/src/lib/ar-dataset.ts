import { z } from "zod";
import type { RackProduct } from "./clothing-rack";

const percentage = z.number().min(0).max(100);
const manifestSchema = z.object({
  version: z.literal(1),
  source: z.literal("AI_GENERATED"),
  items: z
    .array(
      z.object({
        id: z.string().startsWith("ar-v1-"),
        name: z.string(),
        category: z.string(),
        subcategory: z.string(),
        color: z.string(),
        image: z.string().regex(/^\/images\/ar-dataset\/v1\/[a-z]+\.png$/),
        description: z.string(),
        landmarks: z.record(
          z.string(),
          z.tuple([z.number().min(0).max(1), z.number().min(0).max(1)]),
        ),
        metadata: z.object({
          slot: z.enum(["top", "bottom", "outerwear", "dress", "shoes"]),
          x: percentage,
          y: percentage,
          width: percentage.positive(),
          anchorX: percentage,
          anchorY: percentage,
          zIndex: z.number().int().min(0).max(10),
        }),
      }),
    )
    .min(1),
});

export async function loadARDataset(
  signal: AbortSignal,
): Promise<RackProduct[]> {
  const response = await fetch("/images/ar-dataset/v1/manifest.json", {
    signal: AbortSignal.any([signal, AbortSignal.timeout(20_000)]),
  });
  if (!response.ok) throw new Error("AR dataset unavailable");
  const manifest = manifestSchema.parse(await response.json());
  if (
    new Set(manifest.items.map((item) => item.id)).size !==
    manifest.items.length
  )
    throw new Error("Duplicate AR asset IDs");
  return manifest.items.map((item) => ({
    ...item,
    metadata: { ...item.metadata, landmarks: item.landmarks },
    price: null,
    currency: "VND",
    source: "GENERATED",
    frontImage: item.image,
    leftImage: null,
    rightImage: null,
    arAsset: item.image,
    availableSizes: [],
    tryOnEnabled: true,
  }));
}
