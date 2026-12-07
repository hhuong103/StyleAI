"use client";

import Link from "next/link";
import { useState } from "react";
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
  const { state, active, microphone, speaker, subtitle, message } = voice;
  const speaking = state === "SPEAKING" && voice.audioPlaying && speaker;
  const lastUser = [...voice.transcript]
    .reverse()
    .find((turn) => turn.role === "user");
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
      data-chat-expanded={expanded && (active || state === "ERROR")}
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
          active || state === "ERROR" ? "mira-conversation" : "mira-launcher"
        }
      >
        {(active || state === "ERROR") && (
          <header className="mira-conversation-header">
            <span className="mira-conversation-icon">
              <Sparkles size={15} aria-hidden="true" />
            </span>
            <strong>Mira</strong>
            <span className="mira-conversation-status">
              <i aria-hidden="true" />
              {voice.recording ? "Recording" : statusLabels[state]}
            </span>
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
        {speaking && subtitle && (
          <div className="vell-assistant-stage-speech">
            <p tabIndex={0} aria-label="Mira transcript">
              {subtitle}
            </p>
          </div>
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
        {active && (
          <div className="mira-understood">
            {lastUser && (
              <p aria-label="Your last voice message">
                You said: {lastUser.text}
              </p>
            )}
            {voice.brief.outfit_category &&
              voice.brief.outfit_category !== "all" && (
                <p aria-label="Understood occasion">
                  Occasion: <strong>{voice.brief.outfit_category}</strong>
                </p>
              )}
            {voice.turnMode && (
              <form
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
                    placeholder="Actually, an everyday outfit"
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
          </div>
        )}
        {active && (
          <details className="mira-voice-options">
            <summary>Voice options</summary>
            <div>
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
        {(voice.commandReceipt || voice.productLink) && active && (
          <div className="mira-tool-result">
            {voice.commandReceipt && (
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
    </aside>
  );
}
