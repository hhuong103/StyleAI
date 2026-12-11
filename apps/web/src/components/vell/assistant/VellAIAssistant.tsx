"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRealtimeVoice } from "./useRealtimeVoice";
import type { AdvisorBridge } from "./advisor-tools";
import {
  Maximize2,
  Mic,
  Minimize2,
  PhoneOff,
  Play,
  Sparkles,
  Square,
  Volume2,
  VolumeX,
} from "lucide-react";
import { AssistantAvatar } from "./AssistantAvatar";
import { statusLabels } from "./AssistantStatus";
import "./assistant.css";

export function VellAIAssistant({
  bridge,
  outfitKey,
}: {
  bridge?: AdvisorBridge;
  outfitKey: string;
}) {
  const [expanded, setExpanded] = useState(true);
  const [draft, setDraft] = useState("");
  const voice = useRealtimeVoice(bridge);
  const transcriptPanel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const panel = transcriptPanel.current;
    const latest = panel?.querySelector(".mira-transcript > p:last-child");
    if (panel && latest)
      panel.scrollTop +=
        latest.getBoundingClientRect().top -
        panel.getBoundingClientRect().top -
        12;
  }, [voice.transcript, voice.audioPlaying, expanded]);
  const { state, active, microphone, speaker, subtitle, message } = voice;
  const speaking = state === "SPEAKING" && voice.audioPlaying && speaker;
  const lastUser = [...voice.transcript]
    .reverse()
    .find((turn) => turn.role === "user");
  const lastAssistant = [...voice.transcript]
    .reverse()
    .find((turn) => turn.role === "assistant");
  const showReceipt = Boolean(
    voice.commandReceipt && !lastAssistant?.text.includes(voice.commandReceipt),
  );
  const canReply =
    active &&
    !voice.playbackBlocked &&
    (voice.recording ||
      (voice.readyToReply && (state === "LISTENING" || state === "ERROR")));
  const micLabel = voice.turnMode
    ? voice.recording
      ? "Send message"
      : "Start speaking"
    : microphone
      ? "Turn off microphone"
      : "Turn on microphone";
  function downloadTranscript() {
    const blob = new Blob(
      [
        JSON.stringify(
          {
            version: 1,
            provider: voice.provider,
            language: "en",
            turns: voice.transcript,
            style_brief: voice.brief,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "vell-conversation.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <aside
      className="vell-assistant"
      data-state={state.toLowerCase()}
      data-chat-expanded={
        expanded && (active || state === "ERROR" || voice.transcript.length > 0)
      }
      aria-label="Mira — VELL fashion assistant"
    >
      <AssistantAvatar
        outfitKey={outfitKey}
        motion={
          speaking
            ? voice.greeting
              ? "greeting"
              : "speaking"
            : state === "LISTENING" && microphone
              ? "listening"
              : state === "THINKING" || state === "WORKING"
                ? "thinking"
                : "idle"
        }
      />
      <div
        className={
          active || state === "ERROR" || voice.transcript.length > 0
            ? "mira-conversation"
            : "mira-launcher"
        }
      >
        {(active || state === "ERROR" || voice.transcript.length > 0) && (
          <header className="mira-conversation-header">
            <span className="mira-conversation-icon">
              <Sparkles size={15} aria-hidden="true" />
            </span>
            <div className="mira-header-identity">
              <strong>Mira</strong>
              <span className="mira-conversation-status">
                <i aria-hidden="true" />
                {voice.recording ? "Recording" : statusLabels[state]}
              </span>
            </div>
            <button
              type="button"
              className="mira-resize"
              aria-label={expanded ? "Shrink chat" : "Expand chat"}
              title={expanded ? "Shrink chat" : "Expand chat"}
              onClick={() => setExpanded((value) => !value)}
            >
              {expanded ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
            </button>
          </header>
        )}
        <div className="mira-content" ref={transcriptPanel}>
          {speaking && subtitle && (
            <div className="vell-assistant-stage-speech">
              <p tabIndex={0} aria-label="Mira transcript">
                {subtitle}
              </p>
            </div>
          )}
          {state === "ERROR" && (
            <p className="mira-notice" role="alert">
              {message}
            </p>
          )}
          {(state === "CONNECTING" ||
            state === "THINKING" ||
            state === "WORKING") && (
            <p className="mira-notice" role="status">
              {message}
            </p>
          )}
          {active && voice.recording && (
            <p className="mira-notice" role="status">
              {message}
            </p>
          )}
          {(active || voice.transcript.length > 0) && (
            <div className="mira-understood">
              <div
                className="mira-transcript"
                role="log"
                aria-label="Conversation transcript"
                aria-live="polite"
                aria-relevant="additions text"
                tabIndex={0}
              >
                {voice.transcript.map((turn) => (
                  <p
                    key={turn.id}
                    data-role={turn.role}
                    aria-label={
                      turn.id === lastUser?.id
                        ? "Your last voice message"
                        : undefined
                    }
                  >
                    <strong>
                      {turn.role === "user" ? "You said: " : "Mira: "}
                    </strong>
                    {turn.text}
                    {turn.interrupted && <small> (interrupted)</small>}
                  </p>
                ))}
              </div>
              {voice.brief.outfit_category &&
                voice.brief.outfit_category !== "all" && (
                  <p aria-label="Understood occasion">
                    Occasion: <strong>{voice.brief.outfit_category}</strong>
                  </p>
                )}
              <dl
                className="mira-known-facts"
                aria-label="Details Mira understood"
              >
                {(
                  [
                    ["Gender", voice.brief.model_presentation?.toLowerCase()],
                    ["Age", voice.brief.age_group],
                    [
                      "Height",
                      voice.brief.height_cm
                        ? `${voice.brief.height_cm} cm`
                        : null,
                    ],
                    [
                      "Weight",
                      voice.brief.weight_kg
                        ? `${voice.brief.weight_kg} kg`
                        : null,
                    ],
                    ["Style", voice.brief.style],
                    ["Preferences", voice.brief.preferences],
                  ] as const
                )
                  .filter(([, value]) => value && value !== "skip")
                  .map(([label, value]) => (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
              </dl>
            </div>
          )}
          {(showReceipt || voice.productLink) && active && (
            <div className="mira-tool-result">
              {showReceipt && (
                <p className="assistant-command-receipt" aria-live="polite">
                  {voice.commandReceipt}
                </p>
              )}
              {voice.productLink && (
                <a
                  className="assistant-product-link"
                  href={voice.productLink.url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  View product: {voice.productLink.name} ↗
                </a>
              )}
            </div>
          )}
        </div>
        <footer className="mira-composer">
          {active && voice.turnMode && (
            <form
              className="mira-message-form"
              onSubmit={(event) => {
                event.preventDefault();
                if (!canReply || voice.recording || !draft.trim()) return;
                void voice.sendText(draft);
                setDraft("");
              }}
            >
              <label htmlFor="mira-message">
                Type a message or correct what Mira heard
              </label>
              <div>
                <input
                  id="mira-message"
                  value={draft}
                  maxLength={2000}
                  onChange={(event) => setDraft(event.target.value)}
                  placeholder="Message Mira…"
                />
                <button
                  type="submit"
                  disabled={!canReply || voice.recording || !draft.trim()}
                >
                  Send text
                </button>
              </div>
            </form>
          )}
          <div className="mira-turn-controls">
            {!active && voice.loginRequired ? (
              <Link
                className="vell-assistant-name"
                href="/login?returnTo=%2Fvell"
              >
                <Sparkles size={16} />
                <span>
                  <strong>Mira</strong>
                  <small>Sign in to chat</small>
                </span>
              </Link>
            ) : (
              !active && (
                <button
                  type="button"
                  className="vell-assistant-name"
                  aria-label="Talk to VELL"
                  disabled={bridge?.memoryReady === false}
                  onClick={() => void voice.start()}
                >
                  <Sparkles size={16} />
                  <span>
                    <strong>Mira</strong>
                    <small>Talk to VELL</small>
                  </span>
                </button>
              )
            )}
            {voice.playbackBlocked && active && (
              <button
                className="mira-turn-action"
                type="button"
                onClick={voice.resumeAudio}
              >
                <Play size={16} /> Play audio
              </button>
            )}
            {canReply && (
              <button
                type="button"
                className="mira-turn-action"
                aria-label={micLabel}
                aria-pressed={voice.turnMode ? undefined : microphone}
                onClick={
                  voice.turnMode ? voice.recordTurn : voice.toggleMicrophone
                }
              >
                {voice.recording ? <Square size={16} /> : <Mic size={17} />}
                {micLabel}
              </button>
            )}
            {active && (
              <button
                type="button"
                className="mira-end"
                aria-label="End Conversation"
                title="End conversation"
                onClick={voice.end}
              >
                <PhoneOff size={16} />
              </button>
            )}
          </div>
          {active && (
            <details className="mira-voice-options">
              <summary>Voice options</summary>
              <div>
                {voice.turnMode && (
                  <label>
                    <input
                      type="checkbox"
                      checked={voice.autoSend}
                      disabled={voice.recording}
                      onChange={(event) =>
                        voice.setAutoSend(event.target.checked)
                      }
                    />
                    Automatically send after 5 seconds of silence
                  </label>
                )}
                <button
                  type="button"
                  aria-label="Speaker"
                  aria-pressed={speaker}
                  onClick={voice.toggleSpeaker}
                >
                  {speaker ? <Volume2 size={16} /> : <VolumeX size={16} />}
                  {speaker ? "Mute speaker" : "Turn on speaker"}
                </button>
                <button
                  type="button"
                  disabled={!voice.transcript.length}
                  onClick={downloadTranscript}
                >
                  Download transcript ({voice.transcript.length})
                </button>
                {bridge?.setExternalProcessingConsent && (
                  <label className="assistant-image-consent">
                    <input
                      type="checkbox"
                      checked={
                        bridge.context().external_processing_consent === true
                      }
                      onChange={(event) =>
                        bridge.setExternalProcessingConsent?.(
                          event.target.checked,
                        )
                      }
                    />
                    Allow model and product images to be sent to the AI try-on
                    service
                  </label>
                )}
                {Object.keys(voice.brief).length > 0 && (
                  <dl className="assistant-brief">
                    {Object.entries(voice.brief)
                      .filter(([, value]) => value !== null)
                      .map(([key, value]) => (
                        <div key={key}>
                          <dt>{key.replaceAll("_", " ")}</dt>
                          <dd>{String(value)}</dd>
                        </div>
                      ))}
                  </dl>
                )}
              </div>
            </details>
          )}
        </footer>
      </div>
    </aside>
  );
}
