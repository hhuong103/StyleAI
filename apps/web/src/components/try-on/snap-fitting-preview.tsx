"use client";
import { useEffect, useRef, useState } from "react";
import type { CameraKitSession } from "@snap/camera-kit";

export function SnapFittingPreview({ onClose }: { onClose: () => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const cleanup = useRef<() => void>(() => {});
  const generation = useRef(0);
  const [busy, setBusy] = useState(false);
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState(
    "Thử nghiệm một mẫu áo 3D từ Lens Snap. Mẫu trong Lens có thể khác ảnh trên giá đồ.",
  );
  function stop() {
    generation.current++;
    cleanup.current();
    cleanup.current = () => {};
    setBusy(false);
    setRunning(false);
  }
  useEffect(() => {
    const hide = () => {
      if (document.hidden) {
        stop();
        setMessage("Đã tắt camera. Bấm bắt đầu để tiếp tục.");
      }
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
      generation.current++;
      cleanup.current();
      document.removeEventListener("visibilitychange", hide);
    };
  }, []);
  async function start() {
    stop();
    const id = generation.current;
    setBusy(true);
    let session: CameraKitSession | undefined;
    let stream: MediaStream | undefined;
    const release = () => {
      stream?.getTracks().forEach((t) => t.stop());
      void session?.destroy();
      session = undefined;
    };
    cleanup.current = release;
    const stale = () => {
      if (id !== generation.current) {
        release();
        return true;
      }
      return false;
    };
    try {
      const response = await fetch("/try-on/snap-config", {
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      });
      if (!response.ok) throw new Error("Không tải được cấu hình Snap.");
      const config = await response.json();
      if (stale()) return;
      if (!config.configured)
        throw new Error(
          "Chưa có Lens áo 3D và cấu hình Camera Kit. Cần tài khoản Snap, Web API token, Lens Group ID và Lens ID để chạy thử.",
        );
      setMessage("Đang tải Snap Camera Kit và Lens áo…");
      const { bootstrapCameraKit, createMediaStreamSource, Transform2D } =
        await import("@snap/camera-kit");
      const kit = await bootstrapCameraKit({ apiToken: config.apiToken });
      if (stale()) return;
      session = await kit.createSession({ liveRenderTarget: canvas.current! });
      if (stale()) return;
      session.events.addEventListener("error", () => {
        if (id === generation.current) {
          stop();
          setMessage("Lens gặp lỗi. Camera đã tắt; kiểm tra Lens và thử lại.");
        }
      });
      const lens = await kit.lensRepository.loadLens(
        config.lensId,
        config.groupId,
      );
      if (stale()) return;
      stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: "user",
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      });
      if (stale()) return;
      await session.setSource(
        createMediaStreamSource(stream, {
          cameraType: "user",
          transform: Transform2D.MirrorX,
        }),
      );
      if (stale()) return;
      if (!(await session.applyLens(lens)))
        throw new Error("Không áp dụng được Lens áo.");
      if (stale()) return;
      await session.play();
      if (stale()) return;
      setRunning(true);
      setMessage(
        "Lens đang chạy. Hãy thử đứng yên, gập tay, bắt chéo tay và xoay người để kiểm tra áo.",
      );
    } catch (error) {
      release();
      if (id === generation.current)
        setMessage(
          error instanceof Error && error.message.startsWith("Chưa có")
            ? error.message
            : "Không khởi động được Snap. Kiểm tra quyền camera, Web token, Lens Group và quyền truy cập Lens.",
        );
    } finally {
      if (id === generation.current) setBusy(false);
    }
  }
  return (
    <section className="ai-fitting" aria-label="Snap 3D fitting pilot">
      <header className="ai-fitting-header">
        <div>
          <span className="ai-eyebrow">VELL / SNAP CAMERA KIT</span>
          <h2>Thử nghiệm áo 3D trực tiếp</h2>
          <p>Một Lens áo · Theo dõi cơ thể · Kiểm chứng tay áo và che khuất</p>
        </div>
        <button
          className="ai-secondary"
          onClick={() => {
            stop();
            onClose();
          }}
        >
          Đóng phòng thử
        </button>
      </header>
      <p role="status">{message}</p>
      <canvas
        ref={canvas}
        style={{
          width: "100%",
          maxHeight: "65vh",
          objectFit: "contain",
          background: "#1c2a27",
          borderRadius: 16,
        }}
        aria-label="Snap camera output"
      />
      <div className="ai-actions">
        <button
          className="ai-primary"
          disabled={busy || running}
          onClick={() => void start()}
        >
          {busy ? "Đang tải…" : "Bắt đầu thử áo 3D"}
        </button>
        <button
          className="ai-secondary"
          onClick={() => {
            stop();
            setMessage("Đã tắt camera.");
          }}
        >
          Dừng camera
        </button>
      </div>
      <p className="ai-footnote">
        Bắt đầu sẽ tải Lens và kết nối dịch vụ Snap. Micro tắt. Chất lượng áo
        phụ thuộc mô hình 3D và thiết lập vật lý trong Lens; chưa có kết quả
        kiểm chứng trên người thật.
      </p>
    </section>
  );
}
