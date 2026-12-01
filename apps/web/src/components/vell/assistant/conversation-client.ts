import { api, ApiError, json, idempotency } from "@/lib/api";
import type { StyleBrief } from "./advisor-tools";

// Conversation IDs live only for the current page. Reload starts fresh intake.
const pageConversations = new Map<string, string>();

export type OutfitReference = {
  id: string;
  source: "catalog" | "illustrative";
};
export type ConversationMemory = {
  session_id: string;
  studio_session_id: string;
  version: number;
  studio_version: number;
  selected_model_id: string;
  selected_outfit_id: string | null;
  selected_reference: OutfitReference | null;
  fashion_preferences: StyleBrief;
  recommended_outfits: OutfitReference[];
  current_try_on_job_id: string | null;
  conversation_state: {
    view_category?: string;
    preserved_slots?: string[];
    pending_edit?: unknown;
    recommendation_source?: "studio" | "advisor";
  };
};
export type MemoryView = {
  model_id: string;
  recommended_outfits: OutfitReference[];
  selected_reference?: OutfitReference;
  view_category: string;
};

/** Each instance serializes writes. A 409 refreshes state but never replays a mutation. */
export class ConversationClient {
  memory: ConversationMemory | null = null;
  private chain: Promise<unknown> = Promise.resolve();
  private conflicted = false;
  constructor(
    private userId: string,
    private modelId: string,
    private view: () => MemoryView,
    private apply: (
      memory: ConversationMemory,
      outfit?: unknown,
    ) => Promise<void>,
  ) {}
  private key() {
    return `vell-conversation:${this.userId}:${this.modelId}`;
  }
  private rememberModel() {
    if (!this.memory) return;
    this.modelId = this.memory.selected_model_id;
    pageConversations.set(this.key(), this.memory.session_id);
  }
  private exclusive<T>(work: () => Promise<T>): Promise<T> {
    const task = this.chain.then(work);
    this.chain = task.catch(() => {});
    return task;
  }
  async restore() {
    return this.exclusive(async () => {
      const id = pageConversations.get(this.key());
      if (id && /^[0-9a-f-]{36}$/i.test(id)) {
        try {
          this.memory = (
            await api<ConversationMemory>(`/vell/conversations/${id}`)
          ).data;
          if (this.memory.selected_model_id === this.modelId) {
            await this.apply(this.memory);
            return this.memory;
          }
          this.memory = null;
        } catch (error) {
          if (!(error instanceof ApiError) || error.status !== 404) throw error;
        }
      }
      this.memory = (
        await api<ConversationMemory>("/vell/conversations", {
          method: "POST",
          body: json({ model_id: this.modelId }),
        })
      ).data;
      pageConversations.set(this.key(), this.memory.session_id);
      const saved = await this.patchNow(this.view());
      await this.apply(saved);
      return saved;
    });
  }
  private async patchNow(changes: object) {
    if (this.conflicted)
      throw new ApiError(
        409,
        "CONVERSATION_REFRESH_REQUIRED",
        "The conversation changed elsewhere. Restart the voice session to restore it. The previous command was not run.",
      );
    if (!this.memory)
      throw new Error("Conversation memory is not initialized.");
    try {
      this.memory = (
        await api<ConversationMemory>(
          `/vell/conversations/${this.memory.session_id}`,
          {
            method: "PATCH",
            body: json({
              version: this.memory.version,
              studio_version: this.memory.studio_version,
              ...changes,
            }),
          },
        )
      ).data;
      this.rememberModel();
      return this.memory;
    } catch (error) {
      if (
        error instanceof ApiError &&
        ["CONVERSATION_VERSION_CONFLICT", "STUDIO_VERSION_CONFLICT"].includes(
          error.code,
        )
      ) {
        this.conflicted = true;
        await this.refresh();
      }
      throw error;
    }
  }
  async refresh() {
    if (!this.memory)
      throw new Error("Conversation memory is not initialized.");
    this.memory = (
      await api<ConversationMemory>(
        `/vell/conversations/${this.memory.session_id}`,
      )
    ).data;
    return this.memory;
  }
  updatePreferences(brief: StyleBrief) {
    return this.exclusive(() => this.patchNow({ fashion_preferences: brief }));
  }
  sync() {
    return this.exclusive(() => {
      const view = this.view();
      if (
        this.memory?.conversation_state.recommendation_source === "advisor" &&
        this.memory.selected_model_id === view.model_id &&
        this.memory.conversation_state.view_category === view.view_category
      ) {
        const { recommended_outfits: _ordered, ...selection } = view;
        return this.patchNow(selection);
      }
      return this.patchNow(view);
    });
  }
  rememberRecommendations(outfits: OutfitReference[]) {
    return this.exclusive(() =>
      this.patchNow({
        recommended_outfits: outfits,
        recommendation_source: "advisor",
      }),
    );
  }
  command(name: string, args: Record<string, unknown>) {
    return this.exclusive(async () => {
      if (this.conflicted || !this.memory)
        throw new ApiError(
          409,
          "CONVERSATION_REFRESH_REQUIRED",
          "Restart the voice session to load the latest state.",
        );
      try {
        const response = (
          await api<{
            status: string;
            conversation: ConversationMemory;
            outfit?: unknown;
            job_id?: string;
            [key: string]: unknown;
          }>(`/vell/conversations/${this.memory.session_id}/commands`, {
            method: "POST",
            headers: idempotency(),
            body: json({
              version: this.memory.version,
              studio_version: this.memory.studio_version,
              command: { name, arguments: args },
            }),
          })
        ).data;
        this.memory = response.conversation;
        this.rememberModel();
        if (
          [
            "model_selected",
            "recommended",
            "submitted",
            "already_running",
            "outfit_revised",
          ].includes(response.status)
        )
          await this.apply(this.memory, response.outfit);
        return response;
      } catch (error) {
        if (
          error instanceof ApiError &&
          ["CONVERSATION_VERSION_CONFLICT", "STUDIO_VERSION_CONFLICT"].includes(
            error.code,
          )
        ) {
          this.conflicted = true;
          await this.refresh();
        }
        throw error;
      }
    });
  }
  async jobStatus(id: string) {
    if (!this.memory)
      throw new Error("Conversation memory is not initialized.");
    return (
      await api<{
        status: string;
        job_id: string;
        job_status: string;
        stale: boolean;
        result_ready: boolean;
        review_status: string;
        conversation: ConversationMemory;
        [key: string]: unknown;
      }>(`/vell/conversations/${this.memory.session_id}/jobs/${id}`)
    ).data;
  }
  action(input: Record<string, unknown>) {
    return this.exclusive(async () => {
      if (this.conflicted)
        throw new ApiError(
          409,
          "CONVERSATION_REFRESH_REQUIRED",
          "Restart the voice session to load the latest state before editing the outfit.",
        );
      if (!this.memory)
        throw new Error("Conversation memory is not initialized.");
      try {
        const response = (
          await api<{
            status: string;
            conversation: ConversationMemory;
            outfit?: unknown;
            [key: string]: unknown;
          }>(`/vell/conversations/${this.memory.session_id}/actions`, {
            method: "POST",
            body: json({
              ...input,
              version: this.memory.version,
              studio_version: this.memory.studio_version,
            }),
          })
        ).data;
        this.memory = response.conversation;
        this.rememberModel();
        if (["selected", "outfit_revised"].includes(response.status))
          await this.apply(this.memory, response.outfit);
        return response;
      } catch (error) {
        if (
          error instanceof ApiError &&
          ["CONVERSATION_VERSION_CONFLICT", "STUDIO_VERSION_CONFLICT"].includes(
            error.code,
          )
        ) {
          this.conflicted = true;
          await this.refresh();
        }
        throw error;
      }
    });
  }
}
