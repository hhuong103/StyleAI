import { z } from "zod";
import { occasionCategory } from "./occasion-intent";
export const styleBriefSchema = z
  .object({
    height_cm: z.number().finite().min(100).max(250).nullish(),
    weight_kg: z.number().finite().min(25).max(350).nullish(),
    model_name: z.string().trim().min(1).max(100).nullish(),
    age_group: z.string().trim().min(1).max(60).nullish(),
    outfit_category: z
      .enum([
        "all",
        "everyday",
        "athletic",
        "sleep",
        "formal",
        "party",
        "street",
      ])
      .nullish(),
    occasion: z.string().trim().min(1).max(120).nullable().optional(),
    style: z.string().trim().min(1).max(120).nullable().optional(),
    budget_max: z.number().finite().min(0).max(100000000).nullable().optional(),
    currency: z
      .string()
      .regex(/^[A-Z]{3}$/)
      .nullable()
      .optional(),
    preferences: z.string().trim().min(1).max(500).nullable().optional(),
    colors: z
      .array(z.string().trim().min(1).max(40))
      .max(12)
      .nullable()
      .optional(),
    model_presentation: z
      .enum(["FEMALE", "MALE", "ANDROGYNOUS"])
      .nullable()
      .optional(),
  })
  .strict();
export type StyleBrief = z.infer<typeof styleBriefSchema>;

export function withSpokenWardrobeCategory(
  tool: string,
  args: unknown,
  transcript: string,
  brief: StyleBrief = {},
) {
  if (
    tool !== "consult_wardrobe" ||
    !args ||
    typeof args !== "object" ||
    Array.isArray(args)
  )
    return args;
  const category = occasionCategory(transcript);
  if (category !== null) return { ...args, outfit_category: category };
  if (
    /\b(?:for\s+(?:a|an|the|my)\s+|going to\s+|occasion\b|(?:outfit|clothes|clothing|something|wear)\s+for\b)/i.test(
      transcript,
    ) &&
    !/\b(?:save|buy|price|link|keep|replace|try on)\b/i.test(transcript)
  )
    return { ...args, outfit_category: "all" };
  return brief.outfit_category
    ? { ...args, outfit_category: brief.outfit_category }
    : args;
}
