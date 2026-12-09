import { api, ApiError } from "./api";
import type { RackProduct } from "./clothing-rack";
import type { LiveDependencies, GarmentReference } from "./live-ai-session";

export type LiveAIStatus = {
  configured: boolean;
  provider: string;
  model: string;
  maxSessionSeconds: number;
};

export function providerMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return "Sign in to Vell before starting Live AI.";
    const messages: Record<string, string> = {
      LIVE_NOT_CONFIGURED: "Live AI is not enabled on the server yet.",
      LIVE_RATE_LIMITED: "You have opened too many sessions. Try again later.",
      LIVE_PROVIDER_AUTH: "The server does not have access to Live AI yet.",
      LIVE_PROVIDER_CREDITS: "The Live AI account needs more credits.",
      LIVE_PROVIDER_UNAVAILABLE: "Could not connect to Live AI. Try again.",
    };
    return messages[error.code] ?? "Could not start Live AI. Try again later.";
  }
  const code =
    typeof error === "object" && error && "code" in error
      ? String(error.code)
      : "";
  if (code.includes("INSUFFICIENT") || code.includes("CREDIT"))
    return "The Live AI account needs more credits.";
  if (code.includes("AUTH") || code.includes("TOKEN"))
    return "Could not authenticate Live AI. Sign in again or check the server configuration.";
  return "The Live AI connection was interrupted. The session has stopped; you can try again.";
}

export const decartDependencies: LiveDependencies = {
  camera: () =>
    navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        facingMode: "user",
        width: { ideal: 1280 },
        height: { ideal: 720 },
        frameRate: { ideal: 25 },
      },
    }),
  async connect(stream, reference, callbacks, signal) {
    const { createDecartClient, models } = await import("@decartai/sdk");
    signal.throwIfAborted();
    const client = createDecartClient({
      apiKeyProvider: async () => {
        signal.throwIfAborted();
        const { data } = await api<{ apiKey: string }>(
          "/vell/live-try-on/token",
          {
            method: "POST",
            body: JSON.stringify({ consent: true }),
            signal,
          },
        );
        signal.throwIfAborted();
        return data.apiKey;
      },
    });
    try {
      const connection = await client.realtime.connect(stream, {
        model: models.realtime("lucy-vton-3.6"),
        mirror: false, // Both video elements mirror once with CSS, not the input.
        retries: 0, // A new billed session always needs a new user action.
        capacityRetryBudgetMs: 0,
        initialState: {
          image: reference.image,
          prompt: { text: reference.prompt, enhance: false },
        },
        onRemoteStream: callbacks.remote,
        onConnectionQuality: ({ quality }) => callbacks.quality(quality),
        onConnectionChange: (state) => {
          if (state === "reconnecting" || state === "disconnected")
            callbacks.failure(
              "The AI stream disconnected. The session has stopped; press start to reconnect.",
            );
        },
      });
      if (signal.aborted) {
        connection.disconnect();
        signal.throwIfAborted();
      }
      connection.on("error", (error) =>
        callbacks.failure(providerMessage(error)),
      );
      connection.on("sessionEnded", () =>
        callbacks.failure(
          "The service ended the Live AI session. Check your credits or try again later.",
        ),
      );
      return connection;
    } catch (error) {
      throw new Error(providerMessage(error));
    }
  },
};

export async function garmentReference(
  product: RackProduct,
  signal: AbortSignal,
): Promise<GarmentReference> {
  if (!product.arAsset || !product.metadata)
    throw new Error("This garment does not have a reference image yet.");
  const response = await fetch(product.arAsset, { signal });
  if (!response.ok)
    throw new Error("Could not load the garment image. Try again.");
  const bitmap = await createImageBitmap(await response.blob());
  try {
    signal.throwIfAborted();
    // Provider recommends a clean background; flatten alpha onto white, without
    // sending any person image or altering the original downloadable AR asset.
    const canvas = document.createElement("canvas");
    canvas.width = 768;
    canvas.height = 1024;
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    const scale = Math.min(
      canvas.width / bitmap.width,
      canvas.height / bitmap.height,
    );
    ctx.drawImage(
      bitmap,
      (canvas.width - bitmap.width * scale) / 2,
      (canvas.height - bitmap.height * scale) / 2,
      bitmap.width * scale,
      bitmap.height * scale,
    );
    const image = await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob(
        (blob) =>
          blob
            ? resolve(blob)
            : reject(new Error("Could not prepare the garment image.")),
        "image/jpeg",
        0.94,
      ),
    );
    signal.throwIfAborted();
    const target = {
      top: "top",
      outerwear: "top",
      bottom: "bottoms",
      dress: "outfit",
      shoes: "shoes",
    }[product.metadata.slot];
    return {
      image,
      prompt: `Substitute the current ${target} with the ${product.name}, ${product.color}, shown in the reference image. Preserve the garment's fabric, construction and natural fit as the person moves.`,
    };
  } finally {
    bitmap.close();
  }
}
