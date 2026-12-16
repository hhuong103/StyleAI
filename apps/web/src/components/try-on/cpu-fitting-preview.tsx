"use client";

import { useEffect, useRef, useState } from "react";
import styles from "./cpu-fitting-preview.module.css";

const bridge = "/vton";

export function CPUFittingPreview({
  garment,
  onClose,
}: {
  garment: string;
  onClose: () => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const output = useRef<HTMLCanvasElement>(null);
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("Đang mở camera…");
  const [rendered, setRendered] = useState(false);
  const [metrics, setMetrics] = useState("");

  useEffect(() => {
    const player = video.current!;
    const canvas = output.current!;
    const controller = new AbortController();
    const { signal } = controller;
    let stream: MediaStream | undefined;
    let callback: number | undefined;
    function stop() {
      controller.abort();
      if (callback !== undefined) player.cancelVideoFrameCallback(callback);
      stream?.getTracks().forEach((track) => track.stop());
      player.srcObject = null;
      canvas.getContext("2d")?.clearRect(0, 0, canvas.width, canvas.height);
    }
    function fail(message: string) {
      if (signal.aborted) return;
      stop();
      setRendered(false);
      setError(message);
    }
    async function run() {
      if (signal.aborted) return;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: "user",
            width: { ideal: 640 },
            height: { ideal: 480 },
          },
          audio: false,
        });
        if (signal.aborted) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        stream
          .getVideoTracks()[0]
          .addEventListener("ended", () => fail("Camera đã ngắt kết nối."), {
            signal,
          });
        player.srcObject = stream;
        await player.play();
      } catch (e) {
        fail(
          e instanceof DOMException && e.name === "NotAllowedError"
            ? "Hãy cho phép truy cập camera trong trình duyệt rồi thử lại."
            : "Không mở được camera. Kiểm tra thiết bị và đóng ứng dụng khác đang dùng camera.",
        );
        return;
      }
      if (signal.aborted) return;
      setStatus("Đang chuẩn bị áo…");
      const input = document.createElement("canvas");
      const context = input.getContext("2d")!;
      const draw = canvas.getContext("2d")!;
      let session = crypto.randomUUID();
      let sequence = 0;
      let displayed = 0;
      let since = performance.now();
      const latencies: number[] = [];
      document.addEventListener(
        "visibilitychange",
        () => {
          session = crypto.randomUUID();
          since = performance.now();
          latencies.length = 0;
          setMetrics("");
          setRendered(false);
        },
        { signal },
      );
      // Keep one request in flight. Track new video frames without queuing copies.
      let version = 0;
      function trackFrame() {
        version++;
        if (!signal.aborted)
          callback = player.requestVideoFrameCallback(trackFrame);
      }
      if (typeof player.requestVideoFrameCallback === "function") trackFrame();
      let last = -1;
      let side = 512;
      let slow = 0,
        fast = 0,
        misses = 0;
      let connectionFailures = 0;
      let stage = "capture";
      try {
        while (!signal.aborted) {
          stage = "camera frame";
          const current = version || player.currentTime;
          if (document.hidden || current === last || player.readyState < 2) {
            await new Promise((resolve) =>
              setTimeout(resolve, document.hidden ? 200 : 12),
            );
            continue;
          }
          last = current;
          const start = performance.now();
          const capture = String(Math.floor(start));
          const frame = ++sequence;
          const owner = session;
          const stale = () =>
            signal.aborted || owner !== session || document.hidden;
          const scale = Math.min(
            1,
            side / Math.max(player.videoWidth, player.videoHeight),
          );
          const w = 2 * Math.round((player.videoWidth * scale) / 2),
            h = 2 * Math.round((player.videoHeight * scale) / 2);
          if (input.width !== w || input.height !== h) {
            input.width = w;
            input.height = h;
          }
          stage = "drawImage";
          context.drawImage(player, 0, 0, w, h);
          stage = "toBlob";
          const jpeg = await new Promise<Blob | null>((resolve) =>
            input.toBlob(resolve, "image/jpeg", 0.85),
          );
          if (signal.aborted) return;
          if (stale()) continue;
          if (!jpeg) return fail("Không đọc được hình ảnh từ camera.");
          stage = "fetch";
          let response: Response;
          try {
            response = await fetch(
              bridge + "/frame/" + encodeURIComponent(garment),
              {
                method: "POST",
                headers: {
                  Accept: "image/jpeg",
                  "X-Vton-Session": owner,
                  "X-Vton-Frame-Id": String(frame),
                  "X-Vton-Capture": capture,
                },
                body: jpeg,
                signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
              },
            );
            connectionFailures = 0;
          } catch (cause) {
            if (signal.aborted) return;
            if (owner !== session || document.hidden) continue;
            console.error("VTON frame request failed", cause);
            setRendered(false);
            setStatus("Đang kết nối lại dịch vụ thử áo…");
            last = -1;
            if (++connectionFailures >= 6) {
              fail(
                "Không kết nối được dịch vụ thử áo. Hãy tải lại trang rồi thử lại.",
              );
              return;
            }
            await new Promise((resolve) =>
              setTimeout(
                resolve,
                Math.min(2000, 250 * 2 ** (connectionFailures - 1)),
              ),
            );
            continue;
          }
          if (stale() || response.status === 409) {
            await response.body?.cancel();
            continue;
          }
          if (response.status === 429) {
            setRendered(false);
            setStatus("Đang chờ bộ xử lý thử áo…");
            await new Promise((resolve) => setTimeout(resolve, 100));
            continue;
          }
          if (response.status === 404)
            return fail("Chưa có dữ liệu thử cho áo này.");
          if (!response.ok) return fail("Không xử lý được hình ảnh thử áo.");
          if (!response.headers.has("X-Vton-Capture"))
            return fail("Hãy khởi động lại dịch vụ thử áo với phiên bản mới.");
          if (
            frame <= displayed ||
            response.headers.get("X-Vton-Frame-Id") !== String(frame) ||
            response.headers.get("X-Vton-Session") !== owner ||
            response.headers.get("X-Vton-Garment") !== garment ||
            response.headers.get("X-Vton-Capture") !== capture
          ) {
            await response.body?.cancel();
            continue;
          }
          stage = "response";
          const ready = response.headers.get("X-VTON-Rendered") === "true";
          if (signal.aborted) return;
          if (ready) {
            stage = "decode";
            const bitmap = await createImageBitmap(await response.blob());
            if (stale()) {
              bitmap.close();
              continue;
            }
            if (
              canvas.width !== bitmap.width ||
              canvas.height !== bitmap.height
            ) {
              canvas.width = bitmap.width;
              canvas.height = bitmap.height;
            }
            displayed = frame;
            canvas.dataset.frameId = String(frame);
            canvas.dataset.sessionId = owner;
            canvas.dataset.garmentId = garment;
            canvas.dataset.captureMs = capture;
            stage = "display";
            draw.drawImage(bitmap, 0, 0);
            const now = performance.now();
            if (start >= since && !document.hidden) {
              latencies.push(now - start);
              if (now - since >= 1500) {
                const fps = (1000 * latencies.length) / (now - since);
                latencies.sort((a, b) => a - b);
                const median = latencies[Math.floor(latencies.length / 2)];
                setMetrics(`${fps.toFixed(1)} FPS · ${Math.round(median)} ms`);
                latencies.length = 0;
                since = now;
              }
            }
            bitmap.close();
            if (signal.aborted) return;
          } else if (response.body) {
            await response.body.cancel();
          }
          // Hysteresis prevents switching quality on isolated latency spikes.
          const elapsed = performance.now() - start;
          slow = ready && elapsed > 140 ? slow + 1 : 0;
          fast = ready && elapsed < 75 ? fast + 1 : 0;
          misses = ready ? 0 : misses + 1;
          if (slow >= 4 || fast >= 12 || misses >= 3) {
            side =
              misses >= 3
                ? 512
                : Math.min(512, Math.max(384, side + (slow >= 4 ? -64 : 64)));
            slow = fast = misses = 0;
          }
          setRendered(ready);
          setStatus(
            ready
              ? "Đang thử áo · Kích thước chỉ mang tính minh họa"
              : "Giữ vai, hông và hai tay trong khung hình.",
          );
        }
      } catch (cause) {
        if (signal.aborted) return;
        console.error("VTON preview failed", stage, cause);
        fail(
          "Không xử lý được khung hình camera. Hãy tải lại trang rồi thử lại.",
        );
      }
    }
    // Strict Mode cleans up its first effect before this microtask runs.
    queueMicrotask(run);
    window.addEventListener("pagehide", stop, { signal });
    return stop;
  }, [attempt, garment]);

  return (
    <section className={styles.preview} aria-label="Thử áo trực tiếp">
      <div className={styles.frame} hidden={!!error}>
        <video ref={video} muted playsInline aria-label="Camera" />
        <canvas ref={output} hidden={!rendered} aria-label="Kết quả thử áo" />
      </div>
      {error ? <p role="alert">{error}</p> : <p role="status">{status}</p>}
      <div className={styles.actions}>
        {rendered && metrics && (
          <small title="Số khung hình đã ghép mỗi giây và độ trễ trung vị">
            {metrics}
          </small>
        )}
        {error && (
          <button
            onClick={() => {
              setError("");
              setMetrics("");
              setStatus("Đang mở camera…");
              setAttempt((i) => i + 1);
            }}
          >
            Thử lại
          </button>
        )}
        <button onClick={onClose}>{error ? "Đóng" : "Tắt camera"}</button>
      </div>
    </section>
  );
}
