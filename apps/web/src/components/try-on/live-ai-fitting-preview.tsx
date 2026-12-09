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
  selectedId,
  onSelect,
  onClose,
}: {
  garments: RackProduct[];
  selectedId?: string;
  onSelect: (id: string) => void;
  onClose: () => void;
}) {
  const selected =
    garments.find((item) => item.id === selectedId) ?? garments[0];
  const [appliedId, setAppliedId] = useState<string>();
  const [attemptedId, setAttemptedId] = useState<string>();
  const [phase, setPhase] = useState<LivePhase>("off");
  const [message, setMessage] = useState(
    "Open the camera to check your framing before starting.",
  );
  const [consent, setConsent] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [quality, setQuality] = useState("");
  const [seconds, setSeconds] = useState(0);
  const [compare, setCompare] = useState(false);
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
        "The session stopped because you left the fitting screen. Open the camera to continue.",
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
      setAppliedId(selected.id);
      setAttemptedId(selected.id);
      await session.current?.start(reference, status.data.maxSessionSeconds);
    } catch (error) {
      if (!request.signal.aborted) {
        setPhase("error");
        setMessage(
          error instanceof Error
            ? error.message
            : "Could not prepare the garment.",
        );
      }
    } finally {
      if (!request.signal.aborted) setPreparing(false);
    }
  }
  // Serialize garment updates on the existing connection. If the rack changes
  // during an update, the next render applies the latest choice, not a stale one.
  useEffect(() => {
    if (
      phase !== "live" ||
      preparing ||
      !selected ||
      selected.id === attemptedId
    )
      return;
    const product = selected;
    const request = new AbortController();
    preparation.current = request;
    setAttemptedId(product.id);
    setPreparing(true);
    void (async () => {
      try {
        const reference = await garmentReference(product, request.signal);
        if (request.signal.aborted) return;
        if (await session.current?.change(reference)) setAppliedId(product.id);
      } catch {
        if (!request.signal.aborted)
          setMessage(
            "Could not load the new garment; the current garment is still showing. Try again.",
          );
      } finally {
        if (!request.signal.aborted) setPreparing(false);
      }
    })();
  }, [selected, phase, preparing, attemptedId]);

  return (
    <section
      ref={panel}
      className="ai-fitting"
      aria-label="Live AI fitting room"
    >
      <header className="ai-fitting-header">
        <div>
          <span className="ai-eyebrow">VELL / LIVE AI FITTING</span>
          <h2>Try on garments in motion</h2>
          <p>
            Choose a garment, check your camera, then start the AI video. Try on
            one garment at a time.
          </p>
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

      {status.isPending ? (
        <p role="status">Checking the Live AI service…</p>
      ) : status.isError ? (
        <div className="ai-notice" role="alert">
          Could not check the service.{" "}
          <button onClick={() => void status.refetch()}>Check again</button>
        </div>
      ) : !status.data?.configured ? (
        <div className="ai-notice" role="status">
          <strong>Live AI is not enabled yet</strong>
          <p>
            You can still view the original camera feed. An administrator needs
            to connect the Decart service to generate try-on videos.
          </p>
          <button onClick={() => void status.refetch()}>
            Check connection again
          </button>
        </div>
      ) : (
        <p className="ai-service">
          Lucy V-TON · Up to {status.data.maxSessionSeconds} seconds per session
          · Vell sign-in required
        </p>
      )}

      <div
        className={`ai-video-grid ${compare || phase !== "live" ? "" : "ai-output-only"}`}
      >
        <figure className="ai-original">
          <figcaption>
            Original camera <span>On device</span>
          </figcaption>
          <div className="ai-video-frame">
            <video
              ref={original}
              autoPlay
              playsInline
              muted
              aria-label="Original camera"
            />
            {!cameraReady && (
              <div className="ai-video-placeholder">
                <Camera size={30} />
                <p>
                  Stand in a well-lit area and keep your head and the area where
                  you wear the garment in frame.
                </p>
              </div>
            )}
          </div>
        </figure>
        <figure>
          <figcaption>
            AI try-on video{" "}
            <span>{phase === "live" ? "LIVE" : "NOT LIVE"}</span>
          </figcaption>
          <div className="ai-video-frame">
            <video
              ref={transformed}
              autoPlay
              playsInline
              muted
              aria-label="AI try-on video"
              onPlaying={() => session.current?.markRendered()}
              onError={() =>
                session.current?.stop(
                  "Could not play the AI video. The session has stopped.",
                  true,
                )
              }
            />
            {phase !== "live" && (
              <div className="ai-video-placeholder">
                <Sparkles size={30} />
                <p>
                  {phase === "connecting"
                    ? "Waiting for AI video…"
                    : "The AI video will appear here after you start."}
                </p>
              </div>
            )}
          </div>
        </figure>
      </div>
      <div className="ai-session-status">
        <p role={phase === "error" ? "alert" : "status"}>{message}</p>
        {active && (
          <span aria-label="Session duration">
            {seconds}s / {status.data?.maxSessionSeconds}s
          </span>
        )}
      </div>
      {(quality === "poor" || quality === "critical") && (
        <p className="ai-notice">
          Weak connection; the video may lag or stutter.
        </p>
      )}

      <div
        className="ai-garment-strip"
        aria-label="Choose a garment for the AI video"
      >
        {garments
          .filter((g) => g.tryOnEnabled)
          .map((g) => (
            <button
              key={g.id}
              aria-pressed={g.id === selected?.id}
              disabled={preparing || phase === "connecting"}
              onClick={() => onSelect(g.id)}
            >
              {/* Same-origin dataset images, kept separate from the user's video. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={g.arAsset!} alt="" />
              <span>{g.name}</span>
            </button>
          ))}
      </div>
      <p className="ai-selected">
        {preparing
          ? "Preparing garment…"
          : `Selected: ${selected?.name ?? "No garment selected"}`}
        {phase === "live" &&
          ` · Now showing: ${garments.find((g) => g.id === appliedId)?.name ?? ""}`}
      </p>
      {phase === "live" && !preparing && selected?.id !== appliedId && (
        <button
          className="ai-secondary"
          onClick={() => setAttemptedId(undefined)}
        >
          Retry selected garment
        </button>
      )}
      <label className="ai-consent">
        <input
          type="checkbox"
          checked={consent}
          disabled={active || preparing}
          onChange={(e) => setConsent(e.target.checked)}
        />
        <span>
          I agree to send camera video and garment images to Decart when
          starting AI. The service uses credits from the connected account; the
          microphone is always off.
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
            {cameraPending ? "Opening camera…" : "Open camera"}
          </button>
        )}
        <button
          className="ai-primary"
          onClick={() => void start()}
          disabled={
            !selected ||
            !status.data?.configured ||
            !consent ||
            !cameraReady ||
            preparing ||
            active
          }
        >
          <Sparkles size={17} />
          {phase === "connecting" ? "Connecting…" : "Start Live AI"}
        </button>
        {(cameraReady || cameraPending || active) && (
          <button className="ai-secondary" onClick={stop}>
            <CircleStop size={17} />
            Stop and turn off camera
          </button>
        )}
        <button
          className="ai-secondary"
          aria-pressed={compare}
          onClick={() => setCompare(!compare)}
        >
          Compare with original camera
        </button>
        <Link href="/login">Sign in</Link>
      </div>
      <p className="ai-footnote">
        Switching tabs or closing the fitting room will stop the session. AI
        video may have delays and differences in detail; this is a visual
        preview, not a size measurement.
      </p>
    </section>
  );
}
