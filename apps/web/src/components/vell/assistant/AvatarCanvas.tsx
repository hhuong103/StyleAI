"use client";

import { useEffect, useRef } from "react";
import { useAvatarAnimation, type AssistantState } from "./useAvatarAnimation";

interface AvatarCanvasProps {
  state: AssistantState;
  audioPlaying: boolean;
  subtitle: string;
  className?: string;
}

// Mouth region: bottom 30% of canvas, horizontally centred
const MOUTH_REGION = {
  relX: 0.3, // 30% from left
  relY: 0.6, // 60% from top (top of mouth area)
  relW: 0.4, // 40% wide
  relH: 0.12, // 12% tall
};

// Eye positions (relative) – used only for blinking overlay
const LEFT_EYE = { relX: 0.33, relY: 0.345, relRx: 0.08, relRy: 0.028 };
const RIGHT_EYE = { relX: 0.63, relY: 0.345, relRx: 0.08, relRy: 0.028 };

// Glow colours per state
const GLOW_COLOR: Partial<Record<AssistantState, string>> = {
  LISTENING: "rgba(120, 200, 180, 0.55)",
  SPEAKING: "rgba(230, 195, 150, 0.45)",
  THINKING: "rgba(150, 180, 230, 0.50)",
  WORKING: "rgba(150, 180, 230, 0.50)",
  CONNECTING: "rgba(150, 180, 230, 0.40)",
  ERROR: "rgba(230, 100, 100, 0.45)",
};

export function AvatarCanvas({
  state,
  audioPlaying,
  subtitle,
  className,
}: AvatarCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const imageRef = useRef<HTMLImageElement | null>(null);
  const imageLoadedRef = useRef(false);

  const animation = useAvatarAnimation(state, audioPlaying, subtitle);
  const animRef = useRef(animation);
  animRef.current = animation;

  const stateRef = useRef(state);
  stateRef.current = state;

  const rafRef = useRef<number>(0);

  // Load portrait image once
  useEffect(() => {
    const img = new Image();
    img.src = "/images/vell-assistant/vell-ai-portrait.jpg";
    img.onload = () => {
      imageRef.current = img;
      imageLoadedRef.current = true;
    };
  }, []);

  // Drawing loop
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    function draw() {
      if (!canvas || !ctx) return;

      const W = canvas.width;
      const H = canvas.height;
      const anim = animRef.current;
      const curState = stateRef.current;

      // Clear
      ctx.clearRect(0, 0, W, H);

      // ── Save + apply head tilt + breath scale ─────────────────
      ctx.save();
      ctx.translate(W / 2, H * 0.55);
      ctx.rotate((anim.headTilt * Math.PI) / 180);
      ctx.scale(anim.breathScale, anim.breathScale);
      ctx.translate(-W / 2, -H * 0.55);

      // ── Draw portrait image ───────────────────────────────────
      if (imageLoadedRef.current && imageRef.current) {
        const img = imageRef.current;
        // Clip to oval portrait shape
        ctx.save();
        ctx.beginPath();
        ctx.ellipse(W / 2, H * 0.48, W * 0.46, H * 0.49, 0, 0, Math.PI * 2);
        ctx.clip();
        // Cover-fit: fill the clip region preserving aspect ratio
        const imgAspect = img.naturalWidth / img.naturalHeight;
        const canvasAspect = W / H;
        let drawW: number, drawH: number, drawX: number, drawY: number;
        if (imgAspect > canvasAspect) {
          drawH = H;
          drawW = H * imgAspect;
          drawX = (W - drawW) / 2;
          drawY = 0;
        } else {
          drawW = W;
          drawH = W / imgAspect;
          drawX = 0;
          drawY = (H - drawH) * 0.15; // shift slightly upward to show face
        }
        ctx.drawImage(img, drawX, drawY, drawW, drawH);
        ctx.restore();
      } else {
        // Placeholder gradient while image loads
        const grad = ctx.createRadialGradient(
          W / 2,
          H * 0.4,
          0,
          W / 2,
          H * 0.4,
          W * 0.5,
        );
        grad.addColorStop(0, "#5a4a3a");
        grad.addColorStop(1, "#1a140f");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.ellipse(W / 2, H * 0.48, W * 0.46, H * 0.49, 0, 0, Math.PI * 2);
        ctx.fill();
      }

      // ── Glow overlay ──────────────────────────────────────────
      const glowColor = GLOW_COLOR[curState];
      if (glowColor && anim.glowIntensity > 0) {
        const glowGrad = ctx.createRadialGradient(
          W / 2,
          H * 0.48,
          W * 0.1,
          W / 2,
          H * 0.48,
          W * 0.52,
        );
        const alpha = anim.glowIntensity;
        glowGrad.addColorStop(0, "transparent");
        glowGrad.addColorStop(0.7, "transparent");
        glowGrad.addColorStop(1, glowColor.replace(/[\d.]+\)$/, `${alpha})`));
        ctx.save();
        ctx.beginPath();
        ctx.ellipse(W / 2, H * 0.48, W * 0.48, H * 0.51, 0, 0, Math.PI * 2);
        ctx.clip();
        ctx.fillStyle = glowGrad;
        ctx.fillRect(0, 0, W, H);
        ctx.restore();
      }

      // ── Mouth (lip) animation ─────────────────────────────────
      if (curState === "SPEAKING" && anim.mouthOpenness > 0.01) {
        const mx = W * (MOUTH_REGION.relX + MOUTH_REGION.relW / 2);
        const my = H * (MOUTH_REGION.relY + MOUTH_REGION.relH / 2);
        const mw = W * MOUTH_REGION.relW;
        const mh = H * MOUTH_REGION.relH;
        const openH = mh * anim.mouthOpenness;

        ctx.save();
        // Dark lip interior
        ctx.beginPath();
        ctx.ellipse(mx, my, mw * 0.5, openH * 0.5, 0, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(30, 15, 10, 0.75)";
        ctx.fill();

        // Upper lip curve
        ctx.beginPath();
        ctx.moveTo(mx - mw * 0.5, my);
        ctx.bezierCurveTo(
          mx - mw * 0.25,
          my - openH * 0.6,
          mx + mw * 0.25,
          my - openH * 0.6,
          mx + mw * 0.5,
          my,
        );
        ctx.strokeStyle = "rgba(160, 90, 70, 0.8)";
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // Lower lip curve
        ctx.beginPath();
        ctx.moveTo(mx - mw * 0.5, my);
        ctx.bezierCurveTo(
          mx - mw * 0.25,
          my + openH * 0.8,
          mx + mw * 0.25,
          my + openH * 0.8,
          mx + mw * 0.5,
          my,
        );
        ctx.stroke();
        ctx.restore();
      }

      // ── Eye blink overlay ─────────────────────────────────────
      if (anim.eyeOpenness < 0.95) {
        const drawEyeLid = (
          ex: number,
          ey: number,
          erx: number,
          ery: number,
        ) => {
          const closeAmount = 1 - anim.eyeOpenness;
          ctx.save();
          ctx.beginPath();
          // upper lid sweeps down
          ctx.ellipse(
            ex,
            ey,
            erx,
            ery * closeAmount * 2 + 1,
            0,
            Math.PI,
            0,
            true,
          );
          ctx.fillStyle = "rgba(60, 40, 30, 0.95)";
          ctx.fill();
          ctx.restore();
        };
        drawEyeLid(
          W * LEFT_EYE.relX,
          H * LEFT_EYE.relY,
          W * LEFT_EYE.relRx,
          H * LEFT_EYE.relRy,
        );
        drawEyeLid(
          W * RIGHT_EYE.relX,
          H * RIGHT_EYE.relY,
          W * RIGHT_EYE.relRx,
          H * RIGHT_EYE.relRy,
        );
      }

      ctx.restore(); // end head tilt + breath

      rafRef.current = requestAnimationFrame(draw);
    }

    rafRef.current = requestAnimationFrame(draw);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, []); // runs once; reads live values via refs

  // Resize canvas to match CSS display size
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const { width, height } = entry.contentRect;
        if (canvas.width !== width || canvas.height !== height) {
          canvas.width = Math.round(width * devicePixelRatio);
          canvas.height = Math.round(height * devicePixelRatio);
          const ctx = canvas.getContext("2d");
          if (ctx) ctx.scale(devicePixelRatio, devicePixelRatio);
        }
      }
    });
    ro.observe(canvas);
    return () => ro.disconnect();
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className={className ?? "vell-avatar-canvas"}
      aria-hidden="true"
      style={{ width: "100%", height: "100%" }}
    />
  );
}
