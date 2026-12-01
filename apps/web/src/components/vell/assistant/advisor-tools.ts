import { z } from "zod";
import {
  voiceCommandSchemas,
  type VoiceCommandName,
} from "./voice-command-tools";
import type {
  ConversationClient,
  ConversationMemory,
  MemoryView,
} from "./conversation-client";

import { styleBriefSchema, type StyleBrief } from "./style-brief";
export { styleBriefSchema, type StyleBrief } from "./style-brief";
export type AdvisorBridge = {
  memoryReady?: boolean;
  setExternalProcessingConsent?: (value: boolean) => void;
  context: () => Record<string, unknown>;
  requestTryOn: () => Promise<Record<string, unknown>>;
  memoryView?: () => MemoryView;
  applyMemory?: (memory: ConversationMemory, outfit?: unknown) => Promise<void>;
};
export async function executeAdvisorTool(
  name: string,
  input: unknown,
  brief: StyleBrief,
  bridge?: AdvisorBridge,
  memory?: ConversationClient,
) {
  if (Object.hasOwn(voiceCommandSchemas, name)) {
    const parsed =
      voiceCommandSchemas[name as VoiceCommandName].safeParse(input);
    if (!parsed.success)
      return {
        result: { status: "error", code: "INVALID_COMMAND_ARGUMENTS" },
        brief,
      };
    if (!memory)
      return {
        result: { status: "blocked", code: "PERSISTENT_MEMORY_REQUIRED" },
        brief,
      };
    const args: Record<string, unknown> = { ...parsed.data };
    if (name === "start_virtual_tryon") {
      if (bridge?.context().external_processing_consent !== true)
        return {
          result: {
            status: "blocked",
            code: "CONSENT_REQUIRED",
            message:
              "Enable the image processing consent checkbox before requesting try-on. The AI cannot grant consent.",
          },
          brief,
        };
      args.consent_external_processing = true;
    }
    await memory.sync();
    const result = await memory.command(name, args);
    return { result, brief: memory.memory?.fashion_preferences || brief };
  }
  if (name === "update_style_brief") {
    const parsed = styleBriefSchema.safeParse(input);
    if (!parsed.success)
      return {
        result: { status: "error", code: "INVALID_STYLE_BRIEF" },
        brief,
      };
    const next = { ...brief, ...parsed.data };
    if (memory) {
      const saved = await memory.updatePreferences(parsed.data);
      Object.assign(next, saved.fashion_preferences);
    }
    const nextQuestion = !next.outfit_category
      ? "Which category would you like: everyday, athletic, sleep, formal, party or street?"
      : !["MALE", "FEMALE"].includes(next.model_presentation || "")
        ? "Should I match outfits for male or female?"
        : !next.age_group
          ? "How old are you?"
          : !next.height_cm
            ? "What is your height in centimeters?"
            : !next.weight_kg
              ? "What is your weight in kilograms?"
              : null;
    return {
      result: {
        status: "remembered",
        brief: next,
        source: "user_stated_unverified",
        next_question: nextQuestion,
        guidance: nextQuestion
          ? "Ask at most this one question if needed; do not repeat known facts."
          : "The core brief is complete. Call consult_wardrobe with the saved brief; do not ask the core questions again.",
      },
      brief: next,
    };
  }
  if (name === "contextual_outfit_action") {
    const slot = z.enum([
      "INNER_TOP",
      "OUTERWEAR",
      "BOTTOM",
      "FULL_BODY",
      "SHOES",
      "BAG",
      "ACCESSORY",
    ]);
    const parsed = z
      .object({
        action: z.enum([
          "resolve_reference",
          "select_outfit",
          "edit_garment",
          "keep_garments",
        ]),
        outfit_index: z.number().int().min(1).max(50).optional(),
        slot: slot.optional(),
        color_code: z
          .string()
          .regex(/^[A-Z0-9_]{1,40}$/)
          .optional(),
        keep_slots: z.array(slot).max(7).optional(),
        release_slots: z.array(slot).max(7).optional(),
        replacement_product_id: z.string().uuid().optional(),
        replacement_variant_id: z.string().uuid().optional(),
      })
      .strict()
      .safeParse(input);
    if (!parsed.success)
      return {
        result: { status: "error", code: "INVALID_CONTEXT_ACTION" },
        brief,
      };
    if (!memory)
      return {
        result: { status: "blocked", code: "PERSISTENT_MEMORY_REQUIRED" },
        brief,
      };
    await memory.sync();
    return { result: await memory.action(parsed.data), brief };
  }
  if (name === "remember_outfit_recommendations") {
    const parsed = z
      .object({
        outfits: z
          .array(
            z
              .object({
                id: z.string().min(1).max(80),
                source: z.enum(["catalog", "illustrative"]),
              })
              .strict(),
          )
          .max(50),
      })
      .strict()
      .safeParse(input);
    if (!parsed.success)
      return {
        result: { status: "error", code: "INVALID_RECOMMENDATIONS" },
        brief,
      };
    if (!memory)
      return {
        result: { status: "blocked", code: "PERSISTENT_MEMORY_REQUIRED" },
        brief,
      };
    const saved = await memory.rememberRecommendations(parsed.data.outfits);
    return {
      result: {
        status: "remembered",
        recommended_outfits: saved.recommended_outfits,
        conversation: saved,
      },
      brief,
    };
  }
  if (!z.object({}).strict().safeParse(input).success)
    return { result: { status: "error", code: "INVALID_ARGUMENTS" }, brief };
  if (name === "get_studio_context") {
    const saved = memory ? await memory.sync() : null;
    return {
      result: {
        status: "ok",
        brief,
        conversation: saved,
        ...(bridge?.context() || {
          try_on_ready: false,
          reason: "STUDIO_UNAVAILABLE",
        }),
      },
      brief,
    };
  }
  if (name === "request_try_on") {
    if (memory)
      return executeAdvisorTool(
        "start_virtual_tryon",
        {},
        brief,
        bridge,
        memory,
      );
    if (!bridge)
      return {
        result: { status: "blocked", code: "STUDIO_UNAVAILABLE" },
        brief,
      };
    const result = await bridge.requestTryOn();
    return { result, brief };
  }
  return { result: { status: "error", code: "UNKNOWN_TOOL" }, brief };
}
