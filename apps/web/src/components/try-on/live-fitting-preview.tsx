"use client";
import { useEffect, useRef, useState } from "react";
import type { GarmentSlot, Outfit } from "@/lib/clothing-rack";
import { foregroundAlpha } from "@/lib/semantic-occlusion";
import { Cloth3D } from "@/lib/cloth-3d";
import { reliablePoint } from "@/lib/pose-fit";
import { PoseSmoother } from "@/lib/pose-smoothing";
import type { ImageSegmenter, PoseLandmarker } from "@mediapipe/tasks-vision";

export function LiveFittingPreview({
  outfit,
  onClose,
}: {
  outfit: Outfit;
  onRemove: (slot: GarmentSlot) => void;
  onClose: () => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const latest = useRef(outfit);
  latest.current = outfit;
  const [message, setMessage] = useState("Loading body detection…");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false,
      frame = 0,
      stream: MediaStream | undefined,
      engine: PoseLandmarker | undefined;
    let segmenter: ImageSegmenter | undefined;
    let cloth: Cloth3D | undefined;
    const maskCanvas = document.createElement("canvas"),
      foreground = document.createElement("canvas");
    let lastTime = -1,
      lastInference = 0;
    const smoother = new PoseSmoother();
    setError("");
    setMessage("Loading body detection…");
    function stop() {
      stream?.getTracks().forEach((t) => t.stop());
      cancelAnimationFrame(frame);
    }
    async function start() {
      await Promise.resolve();
      if (cancelled) return;
      try {
        cloth = new Cloth3D();
        const { FilesetResolver, PoseLandmarker, ImageSegmenter } =
          await import("@mediapipe/tasks-vision");
        const files = await FilesetResolver.forVisionTasks("/mediapipe");
        if (cancelled) return;
        engine = await PoseLandmarker.createFromOptions(files, {
          baseOptions: {
            modelAssetPath: "/models/pose/pose_landmarker_lite.task",
            delegate: "CPU",
          },
          runningMode: "VIDEO",
          numPoses: 1,
          minPoseDetectionConfidence: 0.5,
          minPosePresenceConfidence: 0.5,
          minTrackingConfidence: 0.5,
        });
        if (cancelled) {
          engine.close();
          return;
        }
        segmenter = await ImageSegmenter.createFromOptions(files, {
          baseOptions: {
            modelAssetPath: "/models/segmentation/selfie_multiclass.tflite",
            delegate: "CPU",
          },
          runningMode: "VIDEO",
          outputCategoryMask: true,
          outputConfidenceMasks: false,
        });
        if (cancelled) {
          segmenter.close();
          return;
        }
        const labels = segmenter.getLabels();
        if (
          !["hair", "face-skin", "body-skin"].every((label) =>
            labels.includes(label),
          )
        )
          throw new Error("Unexpected segmentation labels");
        setMessage("Waiting for camera permission…");
        const next = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: "user",
            width: { ideal: 640 },
            height: { ideal: 480 },
          },
          audio: false,
        });
        if (cancelled) {
          next.getTracks().forEach((t) => t.stop());
          engine.close();
          return;
        }
        stream = next;
        next.getVideoTracks().forEach((t) =>
          t.addEventListener("ended", () => {
            if (!cancelled) {
              stop();
              setError(
                "The camera was disconnected. Reconnect it and try again.",
              );
            }
          }),
        );
        video.current!.srcObject = next;
        await video.current!.play();
        if (cancelled) return;
        function tick(now: number) {
          if (cancelled) return;
          frame = requestAnimationFrame(tick);
          const v = video.current,
            c = canvas.current;
          if (
            !v ||
            !c ||
            v.readyState < 2 ||
            v.currentTime === lastTime ||
            now - lastInference < 66
          )
            return;
          lastTime = v.currentTime;
          lastInference = now;
          try {
            const result = engine!.detectForVideo(v, now);
            const rawPose = result.landmarks[0];
            const pose = smoother.update(rawPose, now);
            if (!pose) cloth!.resetTracking();
            const torsoDetected =
              !!pose &&
              [11, 12, 23, 24].every((i) => reliablePoint(pose[i], 0.35));
            if (c.width !== v.videoWidth || c.height !== v.videoHeight) {
              c.width = v.videoWidth;
              c.height = v.videoHeight;
            }
            const ctx = c.getContext("2d")!;
            ctx.setTransform(1, 0, 0, 1, 0, 0);
            ctx.clearRect(0, 0, c.width, c.height);
            ctx.drawImage(v, 0, 0, c.width, c.height);
            const rendered = pose
              ? cloth!.render(pose, latest.current, c.width, c.height, now)
              : null;
            const count = rendered?.count ?? 0;
            if (rendered) ctx.drawImage(rendered.canvas, 0, 0);
            const hasSelection = Object.keys(latest.current).length > 0;
            if (!torsoDetected) {
              // Framing guide uses the same video coordinates and mirror as
              // the camera; it is never presented as a garment result.
              const cx = c.width / 2,
                cy = c.height * 0.24,
                radius = c.height * 0.11;
              ctx.save();
              ctx.fillStyle = "rgba(12,30,25,.35)";
              ctx.fillRect(0, 0, c.width, c.height);
              ctx.strokeStyle = "rgba(230,244,236,.85)";
              ctx.lineWidth = 2;
              ctx.beginPath();
              ctx.ellipse(cx, cy, radius * 0.75, radius, 0, 0, Math.PI * 2);
              ctx.stroke();
              ctx.beginPath();
              ctx.moveTo(cx - radius * 0.5, cy + radius);
              ctx.bezierCurveTo(
                cx - radius * 2.3,
                cy + radius * 1.4,
                cx - radius * 2.1,
                c.height * 0.65,
                cx - radius * 2.4,
                c.height * 0.94,
              );
              ctx.moveTo(cx + radius * 0.5, cy + radius);
              ctx.bezierCurveTo(
                cx + radius * 2.3,
                cy + radius * 1.4,
                cx + radius * 2.1,
                c.height * 0.65,
                cx + radius * 2.4,
                c.height * 0.94,
              );
              ctx.stroke();
              ctx.restore();
            }
            if (count && pose) {
              const segmented = segmenter!.segmentForVideo(v, now);
              try {
                const mask = segmented.categoryMask;
                if (mask) {
                  maskCanvas.width = mask.width;
                  maskCanvas.height = mask.height;
                  maskCanvas
                    .getContext("2d")!
                    .putImageData(
                      new ImageData(
                        foregroundAlpha(
                          mask.getAsUint8Array(),
                          mask.width,
                          mask.height,
                          labels,
                          pose,
                        ),
                        mask.width,
                        mask.height,
                      ),
                      0,
                      0,
                    );
                  if (
                    foreground.width !== c.width ||
                    foreground.height !== c.height
                  ) {
                    foreground.width = c.width;
                    foreground.height = c.height;
                  }
                  const fg = foreground.getContext("2d")!;
                  fg.globalCompositeOperation = "source-over";
                  fg.clearRect(0, 0, c.width, c.height);
                  fg.drawImage(v, 0, 0, c.width, c.height);
                  fg.globalCompositeOperation = "destination-in";
                  fg.drawImage(maskCanvas, 0, 0, c.width, c.height);
                  ctx.drawImage(foreground, 0, 0);
                }
              } finally {
                segmented.close();
              }
            }
            setMessage(
              !hasSelection
                ? "Stand within the guide, then choose a garment from the rack."
                : count
                  ? "The top follows your shoulders, elbows and wrists · Keep facing the camera"
                  : !pose
                    ? "No person detected yet. Stand in a well-lit area and keep your shoulders and hips in frame; no need to raise your arms."
                    : !torsoDetected
                      ? "Person detected. Step back so the camera can clearly see both shoulders and hips."
                      : "Body detected. There are not enough tracking points to display the garment yet; trousers and skirts require your legs to be visible too.",
            );
            result.close();
          } catch {
            stop();
            setError(
              "Could not continue body detection. Try the camera again.",
            );
          }
        }
        frame = requestAnimationFrame(tick);
      } catch (e) {
        if (!cancelled) {
          stop();
          setError(
            e instanceof DOMException && e.name === "NotAllowedError"
              ? "Camera access was denied. Allow camera access in your browser and try again."
              : "Could not start the camera or detection model. Check your connection and try again.",
          );
        }
      }
    }
    void start();
    return () => {
      cancelled = true;
      stop();
      cloth?.dispose();
      engine?.close();
      segmenter?.close();
    };
  }, [attempt]);
  return (
    <section className="rack-live" aria-label="Body-tracked fitting preview">
      <div className="rack-live-header">
        <div>
          <strong>Live camera · Experimental 3D garments</strong>
          <p>
            The top aligns with your torso and arm movements. Keep your
            shoulders and hips in frame; no need to raise your arms to display
            the top. Camera processing happens on your device. Ivory Cotton Tee
            uses a custom-built 3D T-shirt model with front and back panels and
            connected sleeves. Other garments still use experimental geometry.
            This does not yet reproduce products accurately, remove the top you
            are wearing, or measure actual fit.
          </p>
          <a href="/models/garments/vell-pilot-tee.glb" download>
            Download the 3D T-shirt model (.glb)
          </a>
        </div>
        <button onClick={onClose}>Close camera</button>
      </div>
      {error ? (
        <p role="alert" className="fitting-error">
          {error}{" "}
          <button onClick={() => setAttempt((n) => n + 1)}>Retry camera</button>
        </p>
      ) : (
        <p role="status">{message}</p>
      )}
      <video
        ref={video}
        autoPlay
        playsInline
        muted
        style={{
          position: "absolute",
          width: 1,
          height: 1,
          opacity: 0,
          pointerEvents: "none",
        }}
        aria-hidden="true"
      />
      <canvas
        ref={canvas}
        aria-label="Live camera preview"
        style={{
          display: "block",
          width: "100%",
          height: "auto",
          maxHeight: "65vh",
          objectFit: "contain",
          transform: "scaleX(-1)",
          background: "#253032",
          borderRadius: 18,
        }}
      />
    </section>
  );
}
