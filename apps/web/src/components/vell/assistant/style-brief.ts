import { z } from "zod";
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
  const terms: Record<string, string> = {
    everyday: "everyday",
    "every day": "everyday",
    daily: "everyday",
    casual: "everyday",
    coffee: "everyday",
    cafe: "everyday",
    travel: "everyday",
    athletic: "athletic",
    gym: "athletic",
    workout: "athletic",
    "working out": "athletic",
    exercise: "athletic",
    sport: "athletic",
    sports: "athletic",
    sleep: "sleep",
    sleeping: "sleep",
    sleepwear: "sleep",
    pajama: "sleep",
    pyjama: "sleep",
    pajamas: "sleep",
    formal: "formal",
    office: "formal",
    business: "formal",
    interview: "formal",
    wedding: "formal",
    party: "party",
    celebration: "party",
    "night out": "party",
    birthday: "party",
    street: "street",
    streetwear: "street",
  };
  const categories = new Set<string>();
  let mentioned = false;
  for (const clause of transcript
    .toLowerCase()
    .split(/[,;.!?]|\b(?:but|instead|rather)\b/)) {
    for (const [term, category] of Object.entries(terms)) {
      for (const match of clause.matchAll(new RegExp(`\\b${term}s?\\b`, "g"))) {
        mentioned = true;
        const prefix = clause.slice(0, match.index);
        if (
          !/\b(?:not|no|don't|do not|avoid|except|without|than|of)\b[^,;.!?]*$/.test(
            prefix,
          )
        )
          categories.add(category);
      }
    }
  }
  if (categories.size !== 1 && mentioned)
    return { ...args, outfit_category: "all" };
  if (categories.size !== 1)
    return brief.outfit_category
      ? { ...args, outfit_category: brief.outfit_category }
      : args;
  return { ...args, outfit_category: [...categories][0] };
}
