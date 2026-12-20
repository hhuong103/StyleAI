"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import styles from "./cpu-fitting-preview.module.css";

import { createFrameTrace, type FrameTrace } from "./frame-trace.mjs";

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

  const view = useRef<HTMLSelectElement>(null);
  const [debug, setDebug] = useState(false);
  const [measuring, setMeasuring] = useState(false);
  const [info, setInfo] = useState("");
  const traceRef = useRef<{ id: string; recorder: FrameTrace } | null>(null);
  const rawSwitch = useRef<{
    recorder: FrameTrace;
    frame: number;
    reason: string;
  } | null>(null);
  useLayoutEffect(() => {
    const switched = rawSwitch.current;
    if (
      !rendered &&
      !error &&
      switched?.recorder === traceRef.current?.recorder &&
      switched
    )
      switched.recorder.event("display", switched.frame, {
        status: "raw",
        try_on: true,
        branch: "live_video",
        reason: switched.reason,
      });
    rawSwitch.current = null;
  }, [rendered, error]);
  const observed = useRef({
    capture: 0,
    status: "idle",
    reason: "—",
    ms: null as number | null,
  });
  useEffect(() => {
    setDebug(new URLSearchParams(location.search).get("vtonDebug") === "1");
    return () => {
      traceRef.current?.recorder.stop();
      traceRef.current = null;
    };
  }, []);
  useEffect(() => {
    if (!measuring) return;
    const timer = setInterval(() => {
      const v = observed.current;
      const shown = output.current?.hidden
        ? "camera gốc"
        : output.current?.dataset.frameId;
      setInfo(
        `Capture #${v.capture} · Display ${shown ?? "—"} · ${v.status} · CPU ${v.ms ?? "—"} ms · ${v.reason}`,
      );
    }, 200);
    return () => clearInterval(timer);
  }, [measuring]);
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
          if (traceRef.current && !canvas.hidden)
            rawSwitch.current = {
              recorder: traceRef.current.recorder,
              frame: displayed,
              reason: "reset",
            };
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
      let active: typeof traceRef.current = null;
      let activeFrame = 0;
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
          const run = traceRef.current;
          active = run;
          activeFrame = frame;
          const event = (
            step: string,
            status: string,
            reason: string,
            details: Record<string, unknown> = {},
            id = frame,
          ) => {
            if (!run || run !== traceRef.current) return;
            run.recorder.event(step, id, {
              status,
              reason,
              try_on: true,
              ...details,
            });
            Object.assign(observed.current, {
              capture: frame,
              status: step + " " + status,
              reason,
            });
          };
          const raw = (reason: string) => {
            if (run && run === traceRef.current && !canvas.hidden)
              rawSwitch.current = { recorder: run.recorder, frame, reason };
          };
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
          const camera = run ? [player.videoWidth, player.videoHeight] : null;
          context.drawImage(player, 0, 0, w, h);
          event("capture", "unknown", "ok");
          stage = "toBlob";
          const jpeg = await new Promise<Blob | null>((resolve) =>
            input.toBlob(resolve, "image/jpeg", 0.85),
          );
          if (signal.aborted) return;
          if (stale()) {
            event("drop", "skipped", "stale");
            continue;
          }
          if (!jpeg) event("error", "error", "encode");
          if (!jpeg) return fail("Không đọc được hình ảnh từ camera.");
          stage = "fetch";
          let response: Response;
          try {
            event("send", "unknown", "ok");
            response = await fetch(
              bridge + "/frame/" + encodeURIComponent(garment),
              {
                method: "POST",
                headers: {
                  Accept: "image/jpeg",
                  ...(run
                    ? {
                        "X-Vton-Debug": run.id,
                        "X-Vton-View": view.current?.value ?? "off",
                      }
                    : {}),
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
            const why = signal.aborted
              ? "cancelled"
              : cause instanceof DOMException && cause.name === "TimeoutError"
                ? "timeout"
                : "network";
            event("error", "error", why);
            if (signal.aborted) return;
            if (owner !== session || document.hidden) continue;
            raw(why);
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
          const reason =
            response.status === 409
              ? "stale"
              : response.status === 429
                ? "busy"
                : (response.headers.get("X-Vton-Reason") ??
                  (response.ok ? "unknown" : "renderer"));
          const ready = response.headers.get("X-VTON-Rendered") === "true";
          const receive = () => {
            if (!run || run !== traceRef.current) return;
            const num = (key: string) =>
              response.headers.has(key)
                ? Number(response.headers.get(key))
                : null;
            let meta: Record<string, unknown> = {};
            try {
              meta = JSON.parse(response.headers.get("X-Vton-Trace") ?? "{}");
            } catch {}
            const ms = num("X-VTON-Ms");
            observed.current.ms = ms;
            event(
              "receive",
              ready
                ? "rendered"
                : response.ok || [409, 429].includes(response.status)
                  ? "skipped"
                  : "error",
              ready ? "ok" : reason,
              {
                ...meta,
                geometry:
                  response.headers.get("X-Vton-Run") === run.id
                    ? meta.geometry
                    : undefined,
                camera,
                input: [w, h],
                request_id: frame,
                result_frame_id: num("X-Vton-Frame-Id"),
                compute_ms: ms,
                server_ms: num("X-Vton-Server-Ms"),
              },
              num("X-Vton-Frame-Id") ?? frame,
            );
          };
          if (!ready) receive();
          if (stale() || response.status === 409) {
            if (ready) receive();
            event("drop", "skipped", "stale");
            await response.body?.cancel();
            continue;
          }
          if (response.status === 429) {
            event("drop", "skipped", "busy");
            raw("busy");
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
            if (ready) receive();
            event("drop", "skipped", "stale");
            await response.body?.cancel();
            continue;
          }
          stage = "response";

          if (signal.aborted) return;
          if (ready) {
            stage = "decode";
            const blob = await response.blob();
            receive();
            const bitmap = await createImageBitmap(blob);
            if (stale()) {
              event("drop", "skipped", "stale");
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
            event("display", "rendered", "ok", { source_id: frame });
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
          if (!ready) {
            event("drop", "skipped", reason);
            raw(reason);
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
        active?.recorder.event("error", activeFrame, {
          status: "error",
          reason: stage === "decode" ? "decode" : "renderer",
        });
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
      {debug && (
        <aside aria-label="Runtime diagnostics">
          <label>
            Chẩn đoán D3 khi đo
            <select ref={view} defaultValue="axes">
              <option value="off">Ảnh ghép bình thường</option>
              <option value="axes">Trục tay trên ảnh ghép</option>
              <option value="body">Chỉ thân áo</option>
              <option value="left">Ống trái màn hình</option>
              <option value="right">Ống phải màn hình</option>
            </select>
          </label>
          <small>
            Cam · mốc gốc | Xanh · mốc sử dụng | Dấu cộng hồng · tâm bo
          </small>
          <output>{info || "DEBUG · Chưa đo"}</output>
          <div>
            {measuring ? (
              <>
                <button
                  onClick={() => traceRef.current?.recorder.event("mark")}
                >
                  Đánh dấu lỗi
                </button>
                <button
                  onClick={() => {
                    traceRef.current?.recorder.download();
                    traceRef.current = null;
                    setMeasuring(false);
                  }}
                >
                  Dừng &amp; xuất JSON
                </button>
              </>
            ) : (
              <button
                onClick={() => {
                  const id = crypto.randomUUID();
                  traceRef.current = {
                    id,
                    recorder: createFrameTrace({
                      video: video.current,
                      runId: id,
                    }),
                  };
                  setMeasuring(true);
                }}
              >
                Bắt đầu đo
              </button>
            )}
          </div>
        </aside>
      )}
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
        <button
          onClick={() => {
            traceRef.current?.recorder.event("mark", undefined, {
              try_on: false,
              branch: "manual_stop",
            });
            onClose();
          }}
        >
          {error ? "Đóng" : "Tắt camera"}
        </button>
      </div>
    </section>
  );
}
