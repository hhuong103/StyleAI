"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Camera, CircleStop, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import type { RackProduct } from "@/lib/clothing-rack";
import {
  decartDependencies,
  garmentReference,
  type LiveAIStatus,
} from "@/lib/decart-live";
import { LiveAISession, type LivePhase } from "@/lib/live-ai-session";

export function LiveAIFittingPreview({
  garments,
  initialId,
  onClose,
}: {
  garments: RackProduct[];
  initialId?: string;
  onClose: () => void;
}) {
  const [selectedId, setSelectedId] = useState(initialId ?? garments[0]?.id);
  const selected = garments.find((item) => item.id === selectedId);
  const [phase, setPhase] = useState<LivePhase>("off");
  const [message, setMessage] = useState(
    "Mở camera để kiểm tra khung hình trước khi bắt đầu.",
  );
  const [consent, setConsent] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [quality, setQuality] = useState("");
  const [seconds, setSeconds] = useState(0);
  const [compare, setCompare] = useState(true);
  const original = useRef<HTMLVideoElement>(null);
  const transformed = useRef<HTMLVideoElement>(null);
  const panel = useRef<HTMLElement>(null);
  const session = useRef<LiveAISession | null>(null);
  const preparation = useRef<AbortController | null>(null);
  const [cameraReady, setCameraReady] = useState(false);
  const [cameraPending, setCameraPending] = useState(false);
  const status = useQuery({
    queryKey: ["live-ai-status"],
    queryFn: ({ signal }) =>
      api<LiveAIStatus>("/vell/live-try-on/status", { signal }).then(
        (r) => r.data,
      ),
    retry: 1,
    staleTime: 0,
  });
  const active = phase === "connecting" || phase === "live";

  useEffect(() => {
    const controller = new LiveAISession(decartDependencies, {
      local: (stream) => {
        if (original.current) original.current.srcObject = stream;
        setCameraReady(!!stream);
      },
      remote: (stream) => {
        if (transformed.current) transformed.current.srcObject = stream;
      },
      state: (value, text) => {
        setPhase(value);
        setMessage(text);
      },
      quality: setQuality,
      elapsed: setSeconds,
    });
    session.current = controller;
    panel.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    const leave = () => {
      preparation.current?.abort();
      setPreparing(false);
      setCameraPending(false);
      controller.stop(
        "Đã dừng phiên vì bạn rời màn hình thử đồ. Bấm mở camera để tiếp tục.",
      );
    };
    const hidden = () => {
      if (document.hidden) leave();
    };
    document.addEventListener("visibilitychange", hidden);
    window.addEventListener("pagehide", leave);
    return () => {
      document.removeEventListener("visibilitychange", hidden);
      window.removeEventListener("pagehide", leave);
      preparation.current?.abort();
      controller.dispose();
      session.current = null;
    };
  }, []);

  function stop() {
    preparation.current?.abort();
    setPreparing(false);
    setCameraPending(false);
    session.current?.stop();
  }
  async function openCamera() {
    setCameraPending(true);
    await session.current?.openCamera();
    setCameraPending(false);
  }
  async function start() {
    if (
      !selected ||
      !consent ||
      !status.data?.configured ||
      !cameraReady ||
      preparing ||
      active
    )
      return;
    const request = new AbortController();
    preparation.current = request;
    setPreparing(true);
    try {
      const reference = await garmentReference(selected, request.signal);
      if (request.signal.aborted) return;
      setPreparing(false);
      await session.current?.start(reference, status.data.maxSessionSeconds);
    } catch (error) {
      if (!request.signal.aborted) {
        setPhase("error");
        setMessage(
          error instanceof Error
            ? error.message
            : "Không chuẩn bị được trang phục.",
        );
      }
    } finally {
      if (!request.signal.aborted) setPreparing(false);
    }
  }
  async function change(product: RackProduct) {
    if (preparing || phase === "connecting" || product.id === selectedId)
      return;
    if (phase !== "live") {
      setSelectedId(product.id);
      return;
    }
    const request = new AbortController();
    preparation.current = request;
    setPreparing(true);
    try {
      const reference = await garmentReference(product, request.signal);
      if (request.signal.aborted) return;
      if (await session.current?.change(reference)) setSelectedId(product.id);
    } catch {
      if (!request.signal.aborted)
        setMessage("Không tải được mẫu mới; mẫu hiện tại vẫn được giữ.");
    } finally {
      if (!request.signal.aborted) setPreparing(false);
    }
  }

  return (
    <section
      ref={panel}
      className="ai-fitting"
      aria-label="Live AI fitting room"
    >
      <header className="ai-fitting-header">
        <div>
          <span className="ai-eyebrow">VELL / LIVE AI FITTING</span>
          <h2>Thử trang phục trong chuyển động</h2>
          <p>
            Chọn mẫu, kiểm tra camera rồi bắt đầu video AI. Mỗi lần thử một
            trang phục.
          </p>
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

      {status.isPending ? (
        <p role="status">Đang kiểm tra dịch vụ Live AI…</p>
      ) : status.isError ? (
        <div className="ai-notice" role="alert">
          Không kiểm tra được dịch vụ.{" "}
          <button onClick={() => void status.refetch()}>Kiểm tra lại</button>
        </div>
      ) : !status.data?.configured ? (
        <div className="ai-notice" role="status">
          <strong>Live AI chưa được kích hoạt</strong>
          <p>
            Bạn vẫn có thể xem camera gốc. Quản trị viên cần kết nối dịch vụ
            Decart để tạo video thử đồ.
          </p>
          <button onClick={() => void status.refetch()}>
            Kiểm tra lại kết nối
          </button>
        </div>
      ) : (
        <p className="ai-service">
          Lucy V-TON · Tối đa {status.data.maxSessionSeconds} giây/phiên · Cần
          đăng nhập Vell
        </p>
      )}

      <div className={`ai-video-grid ${compare ? "" : "ai-output-only"}`}>
        <figure className="ai-original">
          <figcaption>
            Camera gốc <span>Trên thiết bị</span>
          </figcaption>
          <div className="ai-video-frame">
            <video
              ref={original}
              autoPlay
              playsInline
              muted
              aria-label="Camera gốc"
            />
            {!cameraReady && (
              <div className="ai-video-placeholder">
                <Camera size={30} />
                <p>
                  Đứng trong vùng sáng, giữ đầu và vùng mặc đồ trong khung hình.
                </p>
              </div>
            )}
          </div>
        </figure>
        <figure>
          <figcaption>
            Video thử đồ AI{" "}
            <span>{phase === "live" ? "ĐANG PHÁT" : "CHƯA PHÁT"}</span>
          </figcaption>
          <div className="ai-video-frame">
            <video
              ref={transformed}
              autoPlay
              playsInline
              muted
              aria-label="Video thử đồ AI"
              onPlaying={() => session.current?.markRendered()}
              onError={() =>
                session.current?.stop(
                  "Không phát được video AI. Phiên đã dừng.",
                  true,
                )
              }
            />
            {phase !== "live" && (
              <div className="ai-video-placeholder">
                <Sparkles size={30} />
                <p>
                  {phase === "connecting"
                    ? "Đang chờ video từ AI…"
                    : "Video AI sẽ xuất hiện tại đây sau khi bắt đầu."}
                </p>
              </div>
            )}
          </div>
        </figure>
      </div>
      <div className="ai-session-status">
        <p role={phase === "error" ? "alert" : "status"}>{message}</p>
        {active && (
          <span aria-label="Thời gian phiên">
            {seconds}s / {status.data?.maxSessionSeconds}s
          </span>
        )}
      </div>
      {(quality === "poor" || quality === "critical") && (
        <p className="ai-notice">Kết nối yếu; video có thể trễ hoặc giật.</p>
      )}

      <div
        className="ai-garment-strip"
        aria-label="Chọn trang phục cho video AI"
      >
        {garments
          .filter((g) => g.tryOnEnabled)
          .map((g) => (
            <button
              key={g.id}
              aria-pressed={g.id === selectedId}
              disabled={preparing || phase === "connecting"}
              onClick={() => void change(g)}
            >
              {/* Same-origin dataset images, kept separate from the user's video. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={g.arAsset!} alt="" />
              <span>{g.name}</span>
            </button>
          ))}
      </div>
      <p className="ai-selected">
        {preparing ? "Đang chuẩn bị trang phục…" : selected?.name}
      </p>
      <label className="ai-consent">
        <input
          type="checkbox"
          checked={consent}
          disabled={active || preparing}
          onChange={(e) => setConsent(e.target.checked)}
        />
        <span>
          Tôi đồng ý gửi video camera và ảnh trang phục tới Decart khi bắt đầu
          AI. Dịch vụ sử dụng tín dụng của tài khoản được kết nối; micro luôn
          tắt.
        </span>
      </label>
      <div className="ai-actions">
        {!cameraReady && (
          <button
            className="ai-primary"
            disabled={cameraPending}
            onClick={() => void openCamera()}
          >
            <Camera size={17} />
            {cameraPending ? "Đang mở camera…" : "Mở camera"}
          </button>
        )}
        <button
          className="ai-primary"
          onClick={() => void start()}
          disabled={
            !status.data?.configured ||
            !consent ||
            !cameraReady ||
            preparing ||
            active
          }
        >
          <Sparkles size={17} />
          {phase === "connecting" ? "Đang kết nối…" : "Bắt đầu Live AI"}
        </button>
        {(cameraReady || cameraPending || active) && (
          <button className="ai-secondary" onClick={stop}>
            <CircleStop size={17} />
            Dừng và tắt camera
          </button>
        )}
        <button
          className="ai-secondary"
          aria-pressed={compare}
          onClick={() => setCompare(!compare)}
        >
          So sánh với camera gốc
        </button>
        <Link href="/login">Đăng nhập</Link>
      </div>
      <p className="ai-footnote">
        Chuyển tab hoặc đóng phòng thử sẽ dừng phiên. Video AI có thể có độ trễ
        và sai khác chi tiết; đây là xem trước hình ảnh, không phải đo kích cỡ.
      </p>
    </section>
  );
}
