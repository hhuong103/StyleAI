import {
  Mic,
  MicOff,
  Volume2,
  VolumeX,
  Captions,
  PhoneOff,
} from "lucide-react";
type Props = {
  microphone: boolean;
  speaker: boolean;
  subtitles: boolean;
  active: boolean;
  pending: boolean;
  onMicrophone: () => void;
  onSpeaker: () => void;
  onSubtitles: () => void;
  onEnd: () => void;
};
export function AssistantVoiceControls(p: Props) {
  return (
    <div className="assistant-controls">
      <button
        aria-label="Microphone"
        aria-pressed={p.microphone}
        disabled={!p.active || p.pending}
        onClick={p.onMicrophone}
      >
        {p.microphone ? <Mic size={17} /> : <MicOff size={17} />}
        <span>
          {p.pending ? "Please wait…" : p.microphone ? "Mic on" : "Mic off"}
        </span>
      </button>
      <button
        aria-label="Speaker"
        aria-pressed={p.speaker}
        onClick={p.onSpeaker}
      >
        {p.speaker ? <Volume2 size={17} /> : <VolumeX size={17} />}
        <span>Speaker</span>
      </button>
      <button
        aria-label="Subtitle"
        aria-pressed={p.subtitles}
        onClick={p.onSubtitles}
      >
        <Captions size={17} />
        <span>Subtitle</span>
      </button>
      <button
        aria-label="End Conversation"
        disabled={!p.active && !p.pending}
        onClick={p.onEnd}
      >
        <PhoneOff size={17} />
        <span>End</span>
      </button>
    </div>
  );
}
