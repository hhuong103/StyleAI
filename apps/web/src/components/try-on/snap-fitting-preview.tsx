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
    "Try an experimental 3D top from a Snap Lens. The garment in the Lens may differ from the image on the rack.",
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
        setMessage("Camera turned off. Press start to continue.");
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
      if (!response.ok)
        throw new Error("Could not load the Snap configuration.");
      const config = await response.json();
      if (stale()) return;
      if (!config.configured)
        throw new Error(
          "Missing 3D garment Lens and Camera Kit configuration. A Snap account, Web API token, Lens Group ID and Lens ID are required to try it.",
        );
      setMessage("Loading Snap Camera Kit and the garment Lens…");
      const { bootstrapCameraKit, createMediaStreamSource, Transform2D } =
        await import("@snap/camera-kit");
      const kit = await bootstrapCameraKit({ apiToken: config.apiToken });
      if (stale()) return;
      session = await kit.createSession({ liveRenderTarget: canvas.current! });
      if (stale()) return;
      session.events.addEventListener("error", () => {
        if (id === generation.current) {
          stop();
          setMessage(
            "The Lens encountered an error. Camera turned off; check the Lens and try again.",
          );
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
        throw new Error("Could not apply the garment Lens.");
      if (stale()) return;
      await session.play();
      if (stale()) return;
      setRunning(true);
      setMessage(
        "The Lens is running. Try standing still, bending your arms, crossing your arms and turning to test the top.",
      );
    } catch (error) {
      release();
      if (id === generation.current)
        setMessage(
          error instanceof Error && error.message.startsWith("Missing")
            ? error.message
            : "Could not start Snap. Check camera permissions, the Web token, Lens Group and Lens access permissions.",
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
          <h2>Live 3D top experiment</h2>
          <p>One garment Lens · Body tracking · Sleeve and occlusion testing</p>
        </div>
        <button
          className="ai-secondary"
          onClick={() => {
            stop();
            onClose();
          }}
        >
          Close fitting room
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
          {busy ? "Loading…" : "Start 3D top try-on"}
        </button>
        <button
          className="ai-secondary"
          onClick={() => {
            stop();
            setMessage("Camera turned off.");
          }}
        >
          Stop camera
        </button>
      </div>
      <p className="ai-footnote">
        Starting will load the Lens and connect to Snap services. The microphone
        is off. Garment quality depends on the 3D model and physics settings in
        the Lens; results have not yet been validated on real people.
      </p>
    </section>
  );
}
