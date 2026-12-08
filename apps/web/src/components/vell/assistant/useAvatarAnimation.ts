import { useEffect, useRef, useState, useCallback } from "react";

export type AssistantState =
  | "IDLE"
  | "LISTENING"
  | "SPEAKING"
  | "THINKING"
  | "WORKING"
  | "CONNECTING"
  | "ERROR"
  | "DISCONNECTED";

export interface AvatarAnimationValues {
  mouthOpenness: number; // 0 = closed, 1 = fully open
  eyeOpenness: number; // 0 = closed, 1 = fully open
  headTilt: number; // degrees, -2 to 2
  glowIntensity: number; // 0 to 1
  breathScale: number; // subtle scale factor ~1.0
}

// Viseme map: each character/phoneme pattern -> openness 0–1
const VOWEL_OPENNESS: Record<string, number> = {
  a: 0.85, // "ah"
  ă: 0.85,
  â: 0.8,
  e: 0.65, // "eh"
  ê: 0.65,
  i: 0.45, // "ee"
  o: 0.75, // "oh"
  ô: 0.75,
  ơ: 0.7,
  u: 0.55, // "oo"
  ư: 0.55,
  y: 0.45,
};

type Viseme = { openness: number; duration: number };

function parseSubtitleToVisemes(subtitle: string): Viseme[] {
  if (!subtitle) return [];
  const visemes: Viseme[] = [];
  const lower = subtitle.toLowerCase();

  for (let i = 0; i < lower.length; i++) {
    const ch = lower[i];
    if (ch === undefined) continue;

    const openness = VOWEL_OPENNESS[ch];
    if (openness !== undefined) {
      // vowel → open mouth
      visemes.push({ openness, duration: 200 });
    } else if (
      ch === " " ||
      ch === "," ||
      ch === "." ||
      ch === "!" ||
      ch === "?"
    ) {
      // pause
      visemes.push({ openness: 0, duration: 120 });
    } else if (ch.match(/[a-zàáâãèéêìíòóôõùúýăđơư]/)) {
      // consonant → slight open
      visemes.push({ openness: 0.15, duration: 90 });
    }
  }

  return visemes;
}

export function useAvatarAnimation(
  state: AssistantState,
  audioPlaying: boolean,
  subtitle: string,
): AvatarAnimationValues {
  const [values, setValues] = useState<AvatarAnimationValues>({
    mouthOpenness: 0,
    eyeOpenness: 1,
    headTilt: 0,
    glowIntensity: 0,
    breathScale: 1,
  });

  // Ref to avoid stale closure in RAF loop
  const stateRef = useRef(state);
  const audioRef = useRef(audioPlaying);
  const subtitleRef = useRef(subtitle);
  stateRef.current = state;
  audioRef.current = audioPlaying;
  subtitleRef.current = subtitle;

  // Animation frame handle
  const rafRef = useRef<number>(0);
  const startTimeRef = useRef<number>(0);

  // Lip sync state
  const visemesRef = useRef<Viseme[]>([]);
  const visemeIndexRef = useRef(0);
  const visemeStartRef = useRef(0);

  // Blink state
  const nextBlinkRef = useRef<number>(0);
  const blinkStartRef = useRef<number>(-1);
  const BLINK_DURATION = 150; // ms

  const scheduleNextBlink = useCallback((now: number) => {
    // random interval 3–6 seconds
    nextBlinkRef.current = now + 3000 + Math.random() * 3000;
  }, []);

  useEffect(() => {
    // Rebuild visemes whenever subtitle changes while SPEAKING
    if (state === "SPEAKING" && audioPlaying) {
      visemesRef.current = parseSubtitleToVisemes(subtitle);
      visemeIndexRef.current = 0;
      visemeStartRef.current = performance.now();
    } else {
      visemesRef.current = [];
      visemeIndexRef.current = 0;
    }
  }, [subtitle, state, audioPlaying]);

  useEffect(() => {
    if (startTimeRef.current === 0) startTimeRef.current = performance.now();
    scheduleNextBlink(performance.now());

    function tick(now: number) {
      const elapsed = now - startTimeRef.current;
      const curState = stateRef.current;
      const curAudio = audioRef.current;

      // ── Mouth (lip sync) ──────────────────────────────────────
      let mouthOpenness = 0;
      if (curState === "SPEAKING" && curAudio) {
        const visemes = visemesRef.current;
        if (visemes.length > 0) {
          // Advance viseme index by time
          let idx = visemeIndexRef.current;
          const tStart = visemeStartRef.current;
          let acc = 0;
          for (let j = 0; j < visemes.length; j++) {
            acc += visemes[j]!.duration;
            if (now - tStart < acc) {
              idx = j;
              break;
            }
            if (j === visemes.length - 1) {
              // past all visemes – loop
              visemeStartRef.current = now;
              idx = 0;
            }
          }
          visemeIndexRef.current = idx;
          const targetOpen = visemes[idx]?.openness ?? 0;
          // smooth toward target
          const prev = values.mouthOpenness;
          mouthOpenness = prev + (targetOpen - prev) * 0.3;
        } else {
          // fallback: sine wave lip movement
          mouthOpenness = 0.4 + Math.sin(elapsed * 0.012) * 0.3;
        }
      }

      // ── Eye blink ─────────────────────────────────────────────
      let eyeOpenness = 1;
      if (now >= nextBlinkRef.current && blinkStartRef.current < 0) {
        blinkStartRef.current = now;
      }
      if (blinkStartRef.current >= 0) {
        const blinkProgress = (now - blinkStartRef.current) / BLINK_DURATION;
        if (blinkProgress < 0.5) {
          eyeOpenness = 1 - blinkProgress * 2; // closing
        } else if (blinkProgress < 1) {
          eyeOpenness = (blinkProgress - 0.5) * 2; // opening
        } else {
          eyeOpenness = 1;
          blinkStartRef.current = -1;
          scheduleNextBlink(now);
        }
      }

      // ── Head tilt ─────────────────────────────────────────────
      let headTilt = 0;
      if (curState === "LISTENING") {
        // subtle oscillation -1 → 0
        headTilt = -0.5 - 0.5 * Math.sin(elapsed * 0.0015);
      } else if (curState === "SPEAKING") {
        headTilt = Math.sin(elapsed * 0.002) * 0.5;
      }

      // ── Glow intensity ────────────────────────────────────────
      let glowIntensity = 0;
      if (curState === "LISTENING") {
        glowIntensity = 0.5 + 0.5 * Math.sin(elapsed * 0.004);
      } else if (
        curState === "THINKING" ||
        curState === "WORKING" ||
        curState === "CONNECTING"
      ) {
        glowIntensity = 0.4 + 0.3 * Math.sin(elapsed * 0.006);
      } else if (curState === "SPEAKING" && curAudio) {
        glowIntensity = 0.2 + 0.1 * Math.sin(elapsed * 0.01);
      }

      // ── Breath scale ──────────────────────────────────────────
      let breathScale = 1;
      if (curState === "IDLE" || curState === "DISCONNECTED") {
        // 4s cycle: 1.0 → 1.003 → 1.0
        breathScale = 1 + 0.003 * Math.sin((elapsed / 4000) * Math.PI * 2);
      }

      setValues({
        mouthOpenness: Math.max(0, Math.min(1, mouthOpenness)),
        eyeOpenness: Math.max(0, Math.min(1, eyeOpenness)),
        headTilt,
        glowIntensity: Math.max(0, Math.min(1, glowIntensity)),
        breathScale,
      });

      rafRef.current = requestAnimationFrame(tick);
    }

    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scheduleNextBlink]);

  return values;
}
