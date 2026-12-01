# Mira — VELL Fashion Assistant

The phase-two UI preview described below has now been replaced by the Realtime transport and Fashion Advisor agent. Current configuration, behavior, tool contracts and acceptance limits are documented in [vell-voice-advisor.md](vell-voice-advisor.md). The character assets and identity remain valid.

## Identity and assets

Mira is a fictional adult stylist, separate from Linh and all try-on models. Warm olive skin, dark espresso side-part bob, silver stud earrings and V lapel pin; slate-blue tailored suit, ivory blouse and loafers. Calm, approachable, editorial styling. Keep this identity unchanged across future renders.

- `apps/web/public/images/vell-assistant/mira-full-body.png`: transparent full-body stage asset.
- `apps/web/public/images/vell-assistant/mira-portrait.png`: matching transparent waist-up portrait.
- `apps/web/src/components/vell/assistant/`: six independent UI components and scoped assistant stylesheet.

Assets generated with built-in ImageGen, not CLI. Prompts recorded in `docs/assistant-prompts.json`. Both PNGs retain alpha; no CSS background removal. Full-body art sits left, below the profile and above Realism on desktop. Mobile uses a compact figure. No changes to model identity, outfit selection, shopping mappings or backend capabilities.

## Assistant UI (phase two)

The six requested components live in `apps/web/src/components/vell/assistant/`: `VellAIAssistant`, `AssistantAvatar`, `AssistantVoiceControls`, `AssistantSubtitle`, `AssistantStatus`, `AssistantSpeechBubble`. The parent owns the local session and device lifecycle. Presentational children receive typed props. `vell-studio.tsx` mounts this independent assistant without touching model/outfit state.

States: IDLE → CONNECTING → LISTENING → THINKING → WORKING → SPEAKING → LISTENING; ERROR handles device/playback failures; End Conversation enters DISCONNECTED. CONNECTING prepares a local preview, not a backend socket. No AI API, recognition, recording, or upload occurs. The UI clearly identifies this preview.

- Talk to VELL opens a local session without requesting microphone permission automatically.
- Microphone explicitly requests audio permission; turning it off stops tracks. Permission rejection and device loss show actionable errors. Pending permission results are invalidated on end, minimize or unmount and late streams are immediately stopped.
- Speaker toggles sample speech; muting cancels playback and pending sample work.
- Subtitle toggles the sample transcript. It is not microphone transcription.
- The explicitly labeled sample-response button demonstrates THINKING and WORKING before playing a fixed English introduction. SPEAKING is entered only on the speech engine's start event. If no English voice exists, the text remains available and an explanation is shown.
- End Conversation cancels timers, speech and microphone tracks and clears subtitles. Restart is available.
- Minimize changes to a compact portrait, stops audio/microphone and pending work, and retains the local session for expanding again.
- Status is exposed as an accessible live region; buttons have labels, toggle state, focus styles and disabled states. Reduced-motion preferences disable avatar animations.

Format remains 2D PNG plus subtle CSS motion. This is not lip-sync, articulated body motion or a 3D/video avatar.

English sample: “Hi, I'm Mira, your VELL fashion assistant. Let's find a look that feels like you.” Playback uses an available English browser voice at rate 0.94; exact voice availability depends on device. No autoplay. [SpeechSynthesis reference](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis).

## Future video adapter acceptance criteria

No video provider selected or configured in this phase. Before adopting one, verify its current official requirements for source image resolution/format, face and hand visibility, full-body (not only talking-head) output, alpha-channel codecs and supported browsers. Test actual transparent output over VELL background, audio timing, cancellation, latency, identity consistency and rights to the synthetic voice. Do not assume a transparent input implies transparent output. A single static PNG cannot supply lip-sync or articulated whole-body animation. Keep the PNG fallback when video or alpha decoding fails.

## Validation (2026-11-19)

- Web typecheck and targeted Prettier checks passed.
- Docker production build passed and deployed to localhost:3002; proxy reloaded.
- Playwright VELL suite: 33 passed, one device-specific skip. Includes local session state flow, subtitles, speaker errors, microphone rejection, late permission cleanup and minimize cleanup on desktop and mobile.
- Desktop/mobile screenshots: `docs/screenshots/vell-assistant-desktop.png` and `vell-assistant-mobile.png`. PNG alpha channels inspected. Native audio quality requires listening on the user's device; automated speech tests cover event/state behavior only.
- Local Windows build hit sandbox EPERM first; elevated retry compiled and prerendered, then exited with the installed Next.js security upgrade warning. Docker build completed. No framework upgrade included in this character-design change.
