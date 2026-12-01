"use client";

import { useEffect, useRef, useState } from "react";

const media = "/images/vell-assistant/mira-video";
type Presentation = "walk-right" | "presenting" | "walk-left";
type ConversationMotion =
  | "idle"
  | "greeting"
  | "listening"
  | "thinking"
  | "speaking";

const nextPresentation: Record<Presentation, Presentation | null> = {
  "walk-right": "presenting",
  presenting: "walk-left",
  "walk-left": null,
};

export function AssistantAvatar({
  motion,
  outfitKey,
}: {
  motion: ConversationMotion;
  outfitKey: string;
}) {
  const [presentation, setPresentation] = useState<Presentation | null>(null);
  const [allowVideo, setAllowVideo] = useState(false);
  const [failed, setFailed] = useState(false);
  const previousOutfit = useRef(outfitKey);
  const queued = useRef(false);
  const stage = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const alphaVerified = useRef(false);
  const animate = allowVideo && !failed;
  const voicePlaying = motion === "greeting" || motion === "speaking";
  const clip = voicePlaying ? motion : (presentation ?? motion);

  useEffect(() => {
    const setting = window.matchMedia("(prefers-reduced-motion: reduce)");
    function update() {
      setAllowVideo(
        !setting.matches &&
          !!document
            .createElement("video")
            .canPlayType('video/webm; codecs="vp9"'),
      );
    }
    update();
    setting.addEventListener("change", update);
    return () => setting.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    if (previousOutfit.current !== outfitKey) {
      previousOutfit.current = outfitKey;
      queued.current = animate;
    }
    if (!animate) {
      queued.current = false;
      setPresentation(null);
    } else if (voicePlaying && presentation) {
      queued.current = true;
      setPresentation(null);
    } else if (
      queued.current &&
      !presentation &&
      (motion === "idle" || motion === "listening")
    ) {
      queued.current = false;
      setPresentation("walk-right");
    }
  }, [animate, outfitKey, presentation, motion, voicePlaying]);

  useEffect(() => {
    const layer = stage.current;
    const player = video.current;
    if (!layer) return;
    if (presentation === "presenting") {
      layer.style.transform = "translateX(14%)";
      return;
    }
    if (!animate || !presentation || !player) {
      layer.style.transform = "";
      return;
    }
    let frame: number;
    function followStep() {
      if (!layer || !player) return;
      const progress =
        Number.isFinite(player.duration) && player.duration > 0
          ? Math.min(1, player.currentTime / player.duration)
          : 0;
      const eased = progress * progress * (3 - 2 * progress);
      const position = presentation === "walk-right" ? eased : 1 - eased;
      layer.style.transform = `translateX(${position * 14}%)`;
      frame = requestAnimationFrame(followStep);
    }
    frame = requestAnimationFrame(followStep);
    return () => cancelAnimationFrame(frame);
  }, [animate, presentation]);

  function checkAlpha(player: HTMLVideoElement) {
    if (alphaVerified.current) return;
    const probe = document.createElement("canvas");
    probe.width = probe.height = 1;
    try {
      const ctx = probe.getContext("2d");
      if (!ctx) {
        setFailed(true);
        return;
      }
      ctx.drawImage(player, 0, 0, 1, 1, 0, 0, 1, 1);
      alphaVerified.current = ctx.getImageData(0, 0, 1, 1).data[3] < 16;
      if (!alphaVerified.current) setFailed(true);
    } catch {
      setFailed(true);
    }
  }

  return (
    <div
      className="vell-assistant-figure"
      data-motion={clip}
      aria-hidden="true"
    >
      <div className="mira-video-stage" ref={stage}>
        <img src={`${media}/poster.webp`} alt="" />
        {animate && (
          <video
            key={clip}
            ref={video}
            src={`${media}/${clip}.webm`}
            muted
            playsInline
            autoPlay
            loop={!presentation && clip !== "greeting"}
            onLoadedData={(event) => checkAlpha(event.currentTarget)}
            onPlaying={(event) => {
              event.currentTarget.dataset.visible = "true";
            }}
            onError={() => setFailed(true)}
            onEnded={() => {
              if (presentation) setPresentation(nextPresentation[presentation]);
            }}
          />
        )}
      </div>
      <div className="vell-assistant-orbit" />
    </div>
  );
}
