import { styleBriefSchema } from "./style-brief";
import { z } from "zod";

const slot = z.enum([
  "INNER_TOP",
  "OUTERWEAR",
  "BOTTOM",
  "FULL_BODY",
  "SHOES",
  "BAG",
  "ACCESSORY",
]);
const optional = <T extends z.ZodType>(schema: T) =>
  schema.nullish().transform((value) => value ?? undefined);
const outfit = { outfit_index: optional(z.number().int().min(1).max(50)) };
export const voiceCommandSchemas = {
  consult_wardrobe: styleBriefSchema,
  select_model: z
    .object({
      model_id: optional(z.string().uuid()),
      model_name: optional(z.string().min(1).max(100)),
      presentation: optional(z.enum(["FEMALE", "MALE", "ANDROGYNOUS"])),
    })
    .strict()
    .refine(
      (value) => !!(value.model_id || value.model_name || value.presentation),
    ),
  recommend_outfits: z
    .object({
      occasion: z.string().regex(/^[A-Z0-9_]{1,40}$/),
      style: optional(z.string().regex(/^[A-Z0-9_]{1,40}$/)),
      budget_max_vnd: optional(z.number().int().positive().max(100000000)),
      preferred_colors: z.array(z.string().min(1).max(40)).max(12).optional(),
    })
    .strict(),
  start_virtual_tryon: z.object(outfit).strict(),
  replace_garment: z
    .object({
      ...outfit,
      slot,
      color_code: optional(z.string().regex(/^[A-Z0-9_]{1,40}$/)),
      keep_slots: z.array(slot).max(7).optional(),
      release_slots: z.array(slot).max(7).optional(),
      replacement_product_id: optional(z.string().uuid()),
      replacement_variant_id: optional(z.string().uuid()),
    })
    .strict(),
  get_outfit_price: z.object(outfit).strict(),
  get_product_link: z.object({ ...outfit, slot }).strict(),
  save_outfit: z
    .object({ ...outfit, name: optional(z.string().min(1).max(120)) })
    .strict(),
} as const;
export type VoiceCommandName = keyof typeof voiceCommandSchemas;
