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
    if (error.status === 401)
      return "Hãy đăng nhập Vell trước khi bắt đầu Live AI.";
    return error.message;
  }
  const code =
    typeof error === "object" && error && "code" in error
      ? String(error.code)
      : "";
  if (code.includes("INSUFFICIENT") || code.includes("CREDIT"))
    return "Tài khoản Live AI cần bổ sung tín dụng.";
  if (code.includes("AUTH") || code.includes("TOKEN"))
    return "Không xác thực được Live AI. Hãy đăng nhập lại hoặc kiểm tra cấu hình máy chủ.";
  return "Kết nối Live AI bị gián đoạn. Phiên đã dừng; bạn có thể thử lại.";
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
              "Luồng AI đã ngắt. Phiên đã dừng; bấm bắt đầu để kết nối lại.",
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
          "Dịch vụ đã kết thúc phiên Live AI. Kiểm tra tín dụng hoặc thử lại sau.",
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
    throw new Error("Trang phục chưa có ảnh tham chiếu.");
  const response = await fetch(product.arAsset, { signal });
  if (!response.ok)
    throw new Error("Không tải được ảnh trang phục. Hãy thử lại.");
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
            : reject(new Error("Không chuẩn bị được ảnh trang phục.")),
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
