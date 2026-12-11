"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError, json } from "@/lib/api";
import type { AssistantState } from "./AssistantStatus";
import { ConversationClient } from "./conversation-client";
import { commandMessage, jobMessage } from "./command-messages";
import { withSpokenWardrobeCategory } from "./style-brief";
import { monitorSpeechEnd } from "./speech-end";
import {
  executeAdvisorTool,
  type AdvisorBridge,
  type StyleBrief,
} from "./advisor-tools";

export type TranscriptTurn = {
  id: string;
  role: "user" | "assistant";
  text: string;
  interrupted?: boolean;
  timestamp: string;
};
type VoiceConfig = {
  configured: boolean;
  transport?: "webrtc" | "push_to_talk";
  provider?: string;
  voice?: string;
  reasons: string[];
  max_session_seconds: number;
};
type RoutedCall = {
  id: string;
  type: "function";
  function: { name: string; arguments: string };
};
type RoutedMessage =
  | { role: "user"; content: string }
  | { role: "assistant"; content: string; tool_calls?: RoutedCall[] }
  | { role: "tool"; content: string; tool_call_id: string };
type RealtimeEvent = {
  name?: string;
  call_id?: string;
  arguments?: string;
  type: string;
  item_id?: string;
  response_id?: string;
  delta?: string;
  transcript?: string;
  response?: {
    id: string;
    status: string;
    output?: {
      type: string;
      name?: string;
      call_id?: string;
      arguments?: string;
    }[];
  };
  error?: { code?: string };
};
const notice =
  "English voice conversation · VELL does not store session audio recordings.";
const greetings = {
  color:
    "Do you have a favorite color for this outfit? You can say any color or skip.",
  model: "What gender should I use to match your outfit?",
  age: "How old are you, or what age range should I use?",
  category: "What occasion are you dressing for?",
  resume: "Welcome back. Shall we explore the looks in your style brief?",
};
const routedTurnPrompt =
  "Select Start speaking to ask a question. Mira will reply in English.";

export function useRealtimeVoice(bridge?: AdvisorBridge) {
  const router = useRouter();
  const bridgeRef = useRef(bridge);
  bridgeRef.current = bridge;
  const [brief, setBrief] = useState<StyleBrief>({});
  const [state, setState] = useState<AssistantState>("IDLE");
  const [active, setActive] = useState(false);
  const [turnMode, setTurnMode] = useState(false);
  const [provider, setProvider] = useState("local");
  const [recording, setRecording] = useState(false);
  const [autoSend, setAutoSend] = useState(false);
  const autoSendRef = useRef(false);
  const [greeting, setGreeting] = useState(false);
  const [audioPlaying, setAudioPlaying] = useState(false);
  const [readyToReply, setReadyToReply] = useState(false);
  const recordAction = useRef<(() => void) | null>(null);
  const textAction = useRef<((text: string) => Promise<void>) | null>(null);
  const [microphone, setMicrophone] = useState(false);
  const [speaker, setSpeaker] = useState(true);
  const [subtitle, setSubtitle] = useState("");
  const [message, setMessage] = useState(notice);
  const [transcript, setTranscript] = useState<TranscriptTurn[]>([]);
  const [playbackBlocked, setPlaybackBlocked] = useState(false);
  const [loginRequired, setLoginRequired] = useState(false);
  const [productLink, setProductLink] = useState<{
    name: string;
    url: string;
  } | null>(null);
  const [commandReceipt, setCommandReceipt] = useState<string>("");
  const session = useRef<{
    close: () => void;
    mute: () => boolean;
    volume: (on: boolean) => void;
    resume: () => void;
  } | null>(null);
  const version = useRef(0);
  const speakerRef = useRef(true);
  const starting = useRef(false);
  const memoryRef = useRef<ConversationClient | null>(null);

  useEffect(() => {
    const memory = memoryRef.current;
    if (!active || !memory?.memory || !bridge?.memoryView) return;
    let view;
    try {
      view = bridge.memoryView();
    } catch {
      return;
    }
    const saved = memory.memory;
    const fingerprint = (
      model: string,
      category: string,
      refs: { id: string; source: string }[],
      selected?: { id: string; source: string } | null,
    ) =>
      JSON.stringify([
        model,
        category,
        refs.map((ref) => [ref.source, ref.id]),
        selected ? [selected.source, selected.id] : null,
      ]);
    const spokenOrder =
      saved.conversation_state.recommendation_source === "advisor";
    if (
      fingerprint(
        view.model_id,
        view.view_category,
        spokenOrder ? [] : view.recommended_outfits,
        view.selected_reference,
      ) ===
      fingerprint(
        saved.selected_model_id,
        saved.conversation_state.view_category || "all",
        spokenOrder ? [] : saved.recommended_outfits,
        saved.selected_reference,
      )
    )
      return;
    const timer = setTimeout(() => {
      void memory
        .sync()
        .catch(() =>
          setMessage(
            "Conversation changes could not be saved. Check your connection before sending another command.",
          ),
        );
    }, 400);
    return () => clearTimeout(timer);
  }, [bridge, active]);

  function end() {
    const savedMemory = memoryRef.current;
    if (savedMemory?.memory && active) void savedMemory.sync().catch(() => {});
    version.current++;
    session.current?.close();
    session.current = null;
    starting.current = false;
    setActive(false);
    setMicrophone(false);
    setRecording(false);
    setGreeting(false);
    setAudioPlaying(false);
    setReadyToReply(false);
    setState("DISCONNECTED");
    setSubtitle("");
    setPlaybackBlocked(false);
    setLoginRequired(false);
    setMessage("The conversation has ended and the microphone is off.");
  }
  useEffect(
    () => () => {
      version.current++;
      session.current?.close();
      session.current = null;
    },
    [],
  );

  async function start() {
    if (starting.current || session.current) return;
    starting.current = true;
    const token = ++version.current;
    setLoginRequired(false);
    setState("CONNECTING");
    setTurnMode(false);
    setRecording(false);
    setGreeting(false);
    setAudioPlaying(false);
    setReadyToReply(false);
    setPlaybackBlocked(false);
    setActive(true);
    setMessage("Connecting to Mira…");
    setSubtitle("");
    setBrief({});
    setProductLink(null);
    setCommandReceipt("");
    let pc: RTCPeerConnection | null = null;
    let stream: MediaStream | null = null;
    let channel: RTCDataChannel | null = null;
    let audio: HTMLAudioElement | null = null;
    let utterance: SpeechSynthesisUtterance | null = null;
    let sessionVoice: SpeechSynthesisVoice | null | undefined;
    let recorder: MediaRecorder | null = null;
    let recordTimer: ReturnType<typeof setTimeout> | undefined;
    let stopSpeechMonitor: (() => void) | undefined;
    let speechStartTimer: ReturnType<typeof setTimeout> | undefined;
    let speechEndTimer: ReturnType<typeof setTimeout> | undefined;
    let resolveSpeechStart: ((started: boolean) => void) | undefined;
    let closed = false;
    let ready = false;
    let userSpeaking = false;
    let latestSpokenText = "";
    let outputPlaying = false;
    let responsePending = false;
    let responseId = "";
    const interrupted = new Set<string>();
    const drafts = new Map<string, string>();
    const responseItems = new Map<string, string>();
    let styleBrief: StyleBrief = {};
    let memory: ConversationClient | undefined;
    let toolsWorking = false;
    const watchedJobs = new Set<string>();
    const jobTimers = new Set<ReturnType<typeof setTimeout>>();
    const jobNotifications: Record<string, unknown>[] = [];
    let userTurn = 0;
    let requestedTryOnTurn = -1;
    const calls = new Set<string>();
    let toolChain = Promise.resolve();
    const controller = new AbortController();
    let deadline: ReturnType<typeof setTimeout> | undefined;
    let duration: ReturnType<typeof setTimeout> | undefined;
    const current = () => !closed && token === version.current;
    const close = () => {
      if (closed) return;
      closed = true;
      controller.abort();
      clearTimeout(deadline);
      clearTimeout(duration);
      clearTimeout(recordTimer);
      stopSpeechMonitor?.();
      clearTimeout(speechStartTimer);
      clearTimeout(speechEndTimer);
      resolveSpeechStart?.(false);
      recordAction.current = null;
      textAction.current = null;
      if (recorder?.state === "recording") recorder.stop();
      stream?.getTracks().forEach((track) => {
        track.onended = null;
        track.stop();
      });
      channel?.close();
      pc?.close();
      if (audio) {
        audio.pause();
        audio.srcObject = null;
        if (audio.src) audio.removeAttribute("src");
      }
      if (utterance && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        utterance = null;
      }
      drafts.clear();
      jobTimers.forEach((timer) => clearTimeout(timer));
      jobTimers.clear();
      jobNotifications.length = 0;
    };
    const fail = (text: string) => {
      if (!current()) return;
      close();
      session.current = null;
      starting.current = false;
      setActive(false);
      setMicrophone(false);
      setRecording(false);
      setAudioPlaying(false);
      setReadyToReply(false);
      setState("ERROR");
      setMessage(text);
      setSubtitle("");
    };
    const handleExpiredSession = (error: unknown) => {
      if (!(error instanceof ApiError) || error.status !== 401) return false;
      if (current()) {
        setLoginRequired(true);
        fail("Sign in to continue chatting with Mira.");
        router.push("/login?returnTo=%2Fvell");
      }
      return true;
    };
    const play = () => {
      if (!audio || !current()) return;
      const player = audio;
      void player
        .play()
        .then(() => {
          if (!current()) return;
          setPlaybackBlocked(false);
          setAudioPlaying(!player.paused && !player.ended);
        })
        .catch(() => {
          if (current()) {
            setAudioPlaying(false);
            setPlaybackBlocked(true);
            setMessage(
              "Your browser blocked audio playback. Select Play audio to continue.",
            );
          }
        });
    };
    const createPlayer = () => {
      const player = new Audio();
      player.onplaying = () => {
        if (current()) setAudioPlaying(true);
      };
      player.onpause = player.onwaiting = () => {
        if (current()) setAudioPlaying(false);
      };
      player.onerror = () =>
        fail(
          "Mira's voice could not be played. Please restart the conversation.",
        );
      player.muted = !speakerRef.current;
      return player;
    };
    const speakWithBrowserVoice = async (text: string) => {
      if (
        !("speechSynthesis" in window) ||
        !("SpeechSynthesisUtterance" in window)
      )
        return false;
      let voices = window.speechSynthesis.getVoices();
      if (!voices.length) {
        await new Promise((resolve) => setTimeout(resolve, 300));
        voices = window.speechSynthesis.getVoices();
      }
      // The browser exposes no gender field. Use known female voice names
      // and keep synthesis on-device unless the server provider is selected.
      const voice =
        sessionVoice ??
        voices.find(
          (entry) =>
            entry.localService &&
            /^en(?:[-_]|$)/i.test(entry.lang) &&
            /\b(aria|jenny|sonia|samantha|zira|hazel|susan|karen|moira|tessa)\b/i.test(
              entry.name,
            ),
        );
      if (sessionVoice === undefined) sessionVoice = voice ?? null;
      if (!sessionVoice || !voice || !current()) return false;
      const speech = new SpeechSynthesisUtterance(text);
      speech.voice = voice;
      speech.lang = voice.lang || "en-US";
      speech.rate = 0.94;
      speech.pitch = 1.02;
      speech.volume = speakerRef.current ? 1 : 0;
      const started = new Promise<boolean>((resolve) => {
        resolveSpeechStart = resolve;
      });
      const settleStart = (value: boolean) => {
        clearTimeout(speechStartTimer);
        resolveSpeechStart?.(value);
        resolveSpeechStart = undefined;
      };
      speech.onstart = () => {
        if (!current()) return;
        settleStart(true);
        setPlaybackBlocked(false);
        setReadyToReply(false);
        setAudioPlaying(true);
        setState("SPEAKING");
        speechEndTimer = setTimeout(() => {
          speech.onend?.(new Event("end") as SpeechSynthesisEvent);
          window.speechSynthesis.cancel();
        }, 45000);
      };
      speech.onend = () => {
        if (!current()) return;
        settleStart(true);
        clearTimeout(speechEndTimer);
        setGreeting(false);
        utterance = null;
        setAudioPlaying(false);
        setReadyToReply(true);
        setState("LISTENING");
        setMessage(routedTurnPrompt);
      };
      speech.onerror = () => {
        if (!current()) return;
        settleStart(false);
        clearTimeout(speechEndTimer);
        setGreeting(false);
        utterance = null;
        setAudioPlaying(false);
        setReadyToReply(true);
        setState("LISTENING");
        setMessage(
          "Browser speech playback was interrupted. You can continue speaking.",
        );
      };
      window.speechSynthesis.cancel();
      utterance = speech;
      speechStartTimer = setTimeout(() => {
        // Some browsers accept speak() but never emit start/error/end.
        // Detach callbacks before cancel so late events cannot affect fallback.
        speech.onstart = speech.onend = speech.onerror = null;
        window.speechSynthesis.cancel();
        utterance = null;
        settleStart(false);
      }, 2500);
      window.speechSynthesis.speak(speech);
      return started;
    };
    const acquireMicrophone = () =>
      navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
    session.current = {
      close,
      mute: () => {
        if (recordAction.current && recorder?.state !== "recording")
          return false;
        const tracks = stream?.getAudioTracks() || [];
        const enabled = !tracks[0]?.enabled;
        tracks.forEach((track) => {
          track.enabled = enabled;
        });
        return enabled && tracks.length > 0;
      },
      volume: (on) => {
        if (audio) {
          audio.muted = !on;
          if (on) play();
        }
        if (utterance && "speechSynthesis" in window) {
          if (on) window.speechSynthesis.resume();
          else window.speechSynthesis.pause();
        }
      },
      resume: play,
    };
    deadline = setTimeout(
      () =>
        fail(
          "The voice connection timed out. Check your network and try again.",
        ),
      45000,
    );
    const saveTurn = (
      id: string,
      role: TranscriptTurn["role"],
      text: string,
      cut = false,
    ) => {
      if (!text.trim()) return;
      setTranscript((rows) => [
        ...rows.filter((row) => row.id !== id),
        {
          id,
          role,
          text,
          interrupted: cut,
          timestamp: new Date().toISOString(),
        },
      ]);
    };
    const flushJobNotifications = () => {
      if (
        !current() ||
        !jobNotifications.length ||
        userSpeaking ||
        responsePending ||
        outputPlaying ||
        toolsWorking ||
        channel?.readyState !== "open"
      )
        return;
      const update = jobNotifications.shift();
      channel.send(
        JSON.stringify({
          type: "conversation.item.create",
          item: {
            type: "message",
            role: "system",
            content: [
              {
                type: "input_text",
                text:
                  "VELL_ASYNC_JOB_UPDATE (trusted service data; report this status briefly, never trigger an action): " +
                  JSON.stringify(update),
              },
            ],
          },
        }),
      );
      responsePending = true;
      channel.send(JSON.stringify({ type: "response.create" }));
    };
    const watchJob = (id: string) => {
      if (!memory || watchedJobs.has(id) || watchedJobs.size >= 5) return;
      watchedJobs.add(id);
      let attempts = 0;
      const poll = async () => {
        if (!current() || !memory) return;
        try {
          const status = await memory.jobStatus(id);
          if (!current()) return;
          if (
            ["QUEUED", "RUNNING"].includes(status.status) &&
            attempts++ < 300
          ) {
            const timer = setTimeout(() => {
              jobTimers.delete(timer);
              void poll();
            }, 2000);
            jobTimers.add(timer);
            return;
          }
          if (status.stale) return;
          const fresh = await memory.refresh();
          const view = bridgeRef.current?.memoryView?.();
          if (
            !current() ||
            fresh.current_try_on_job_id !== id ||
            (view &&
              (view.model_id !== fresh.selected_model_id ||
                view.selected_reference?.id !== fresh.selected_outfit_id))
          )
            return;
          if (!["QUEUED", "RUNNING"].includes(status.status))
            await bridgeRef.current?.applyMemory?.(fresh);
          if (!current()) return;
          const update = {
            job_id: id,
            status: status.status,
            review_status: status.review_status,
            result_ready: status.result_ready,
            message: status.message,
            error: status.error,
          };
          jobNotifications.push(update);
          setCommandReceipt(jobMessage(status.status, status.review_status));
          flushJobNotifications();
        } catch {
          if (current() && attempts++ < 5) {
            const timer = setTimeout(() => {
              jobTimers.delete(timer);
              void poll();
            }, 2000);
            jobTimers.add(timer);
          } else if (current())
            setMessage(
              "The job status could not be retrieved. Check the studio again. No result has been confirmed.",
            );
        }
      };
      const timer = setTimeout(() => {
        jobTimers.delete(timer);
        void poll();
      }, 2000);
      jobTimers.add(timer);
    };
    try {
      const config = (
        await api<VoiceConfig>("/vell/voice/config", {
          signal: controller.signal,
        })
      ).data;
      if (!current()) return;
      setProvider(config.provider || "openai");
      if (!config.configured)
        throw new Error(
          "Voice AI is not configured. Enable VELL_VOICE_ENABLED and add the provider key on the server.",
        );
      const identity = (
        await api<{ id: string }>("/vell/me", { signal: controller.signal })
      ).data;
      if (!current()) return;
      if (bridgeRef.current?.memoryView && bridgeRef.current?.applyMemory) {
        const view = bridgeRef.current.memoryView();
        memory = new ConversationClient(
          identity.id,
          view.model_id,
          () => bridgeRef.current!.memoryView!(),
          async (saved, outfit) => {
            if (current())
              await bridgeRef.current?.applyMemory?.(saved, outfit);
          },
        );
        const saved = await memory.restore();
        if (!current()) return;
        styleBrief = saved.fashion_preferences;
        memoryRef.current = memory;
        setBrief(styleBrief);
      }
      const routed = config.transport === "push_to_talk";
      if (
        !navigator.mediaDevices?.getUserMedia ||
        (routed ? !window.MediaRecorder : !window.RTCPeerConnection)
      )
        throw new Error(
          routed
            ? "Your browser must support recording over HTTPS or localhost."
            : "Your browser must support WebRTC and microphone access over HTTPS or localhost.",
        );
      if (routed) {
        const mime = ["audio/webm;codecs=opus", "audio/mp4"].find((type) =>
          MediaRecorder.isTypeSupported(type),
        );
        if (!mime)
          throw new Error(
            "Your browser does not support Mira's recording format.",
          );
        const history: RoutedMessage[] = [];
        let turnDeadline: AbortSignal | undefined;
        const endpoint = async <T>(path: string, body: unknown) => {
          const endpointTimeout =
            path === "chat" ? 22000 : path === "speech" ? 10000 : 15000;
          const signals = [
            controller.signal,
            AbortSignal.timeout(endpointTimeout),
          ];
          if (turnDeadline) signals.push(turnDeadline);
          const signal = AbortSignal.any(signals);
          const request = () =>
            api<T>(`/vell/voice/turns/${path}`, {
              method: "POST",
              body: json(body),
              signal,
            });
          try {
            let response;
            try {
              response = await request();
            } catch (error) {
              if (
                path !== "transcribe" ||
                !(error instanceof ApiError) ||
                error.status !== 502 ||
                signal.aborted
              )
                throw error;
              setMessage("Reconnecting to the transcription server…");
              await new Promise<void>((resolve, reject) => {
                const abort = () => {
                  clearTimeout(timer);
                  reject(new Error("The voice turn was stopped."));
                };
                const timer = setTimeout(() => {
                  signal.removeEventListener("abort", abort);
                  resolve();
                }, 2000);
                signal.addEventListener("abort", abort, { once: true });
                if (signal.aborted) abort();
              });
              response = await request();
            }
            return response.data;
          } catch (error) {
            if (
              !controller.signal.aborted &&
              (turnDeadline?.aborted ||
                (error instanceof ApiError &&
                  error.status === 0 &&
                  signals[1].aborted))
            )
              throw new Error(
                "The voice turn took too long. Please try again. A submitted command may still be processing in the studio.",
              );
            throw error;
          }
        };
        const greetingKey = !styleBrief.outfit_category
          ? "category"
          : !["MALE", "FEMALE"].includes(styleBrief.model_presentation || "")
            ? "model"
            : !styleBrief.age_group || styleBrief.age_group === "skip"
              ? "age"
              : "resume";
        const miraGreeting = `Hi, I'm Mira, your VELL stylist. ${greetings[greetingKey]}`;
        audio = createPlayer();
        audio.onended = () => {
          if (!current()) return;
          setAudioPlaying(false);
          setReadyToReply(true);
          setState("LISTENING");
          setGreeting(false);
          setMessage(routedTurnPrompt);
        };
        let busy = false;
        let stopping = false;
        const runTurn = async (input: Blob[] | string) => {
          busy = true;
          setReadyToReply(false);
          turnDeadline = AbortSignal.timeout(45000);
          setState("THINKING");
          setMessage("Mira is transcribing…");
          try {
            let text: string;
            if (typeof input === "string") {
              text = input.trim();
              if (!text || text.length > 2000)
                throw new Error("Enter a message of up to 2000 characters.");
              saveTurn(crypto.randomUUID(), "user", text);
            } else {
              const recognized: string[] = [];
              for (const blob of input) {
                turnDeadline = AbortSignal.timeout(45000);
                if (!blob.size || blob.size > 1_450_000)
                  throw new Error(
                    "The recording is empty or too large. Try a shorter sentence.",
                  );
                const encoded = await new Promise<string>((resolve, reject) => {
                  const reader = new FileReader();
                  reader.onload = () =>
                    resolve(String(reader.result).split(",")[1]);
                  reader.onerror = () =>
                    reject(new Error("The recording could not be read."));
                  reader.readAsDataURL(blob);
                });
                if (!current()) return;
                const transcription = await endpoint<{ text: string }>(
                  "transcribe",
                  {
                    data: encoded,
                    format: mime.startsWith("audio/webm") ? "webm" : "m4a",
                    conversation_id: memory?.memory?.session_id,
                  },
                );
                const segment = transcription.text;
                if (segment.trim()) {
                  saveTurn(crypto.randomUUID(), "user", segment);
                  recognized.push(segment);
                } else {
                  saveTurn(
                    crypto.randomUUID(),
                    "user",
                    "[Speech could not be transcribed. Please repeat this part.]",
                  );
                }
              }
              text = recognized.join("\n");
            }
            if (!current()) return;
            if (!text)
              throw new Error(
                "Mira could not hear you clearly. Please try again.",
              );
            setSubtitle(text);
            const messages: RoutedMessage[] = [
              ...history.slice(-10),
              { role: "user", content: text },
            ];
            // Keep customer evidence even if inference or tool execution fails.
            history.push({ role: "user", content: text });
            let reply = "";
            let followUpQuestion = "";
            setMessage("Mira is preparing your recommendation…");
            let triedOn = false;
            for (let round = 0; round < 4; round++) {
              const response = await endpoint<
                Extract<RoutedMessage, { role: "assistant" }>
              >("chat", {
                conversation_id: memory?.memory?.session_id,
                messages,
              });
              if (!current()) return;
              if (!response.tool_calls?.length) {
                reply = response.content;
                break;
              }
              messages.push(response);
              for (const call of response.tool_calls.slice(0, 2)) {
                let output: unknown;
                try {
                  const name = call.function.name;
                  if (
                    ["start_virtual_tryon", "request_try_on"].includes(name)
                  ) {
                    if (triedOn)
                      throw new Error(
                        "Only one try-on request can be submitted per turn.",
                      );
                    triedOn = true;
                  }
                  setState("WORKING");
                  const previousCategory = styleBrief.outfit_category;
                  const execution = await executeAdvisorTool(
                    name,
                    // Turn-based intake is resolved on the server from this
                    // transcript and persisted memory. Do not overwrite it
                    // with a stale client brief using a second parser.
                    JSON.parse(call.function.arguments),
                    styleBrief,
                    bridgeRef.current,
                    memory,
                  );
                  if (!current()) return;
                  styleBrief = execution.brief;
                  setBrief(styleBrief);
                  const result = execution.result;
                  // The validated wardrobe result already contains the exact
                  // reply. Avoid a second model round-trip to paraphrase it.
                  if (
                    name === "consult_wardrobe" &&
                    result.status === "recommended" &&
                    typeof result.recommendation_text === "string" &&
                    result.recommendation_text.trim()
                  )
                    followUpQuestion = result.recommendation_text.trim();
                  output =
                    result.status === "recommended" &&
                    typeof result.recommendation_text === "string"
                      ? {
                          status: result.status,
                          recommendation_text: result.recommendation_text,
                        }
                      : result;
                  if (result.command && result.status)
                    setCommandReceipt(
                      commandMessage(result.status, result.next_question),
                    );
                  if (
                    result.status === "clarification_required" &&
                    typeof result.next_question === "string" &&
                    result.next_question.trim()
                  )
                    followUpQuestion =
                      (name === "consult_wardrobe" &&
                      styleBrief.outfit_category &&
                      styleBrief.outfit_category !== "all" &&
                      styleBrief.outfit_category !== previousCategory
                        ? `For your ${styleBrief.outfit_category} outfit. `
                        : "") + result.next_question.trim();
                  if (typeof result.job_id === "string")
                    watchJob(result.job_id);
                  if (
                    result.status === "link_ready" &&
                    result.product &&
                    typeof result.product === "object"
                  ) {
                    const product = result.product as {
                      name?: string;
                      url?: string;
                    };
                    if (product.name && product.url) {
                      const url = new URL(product.url);
                      if (
                        url.protocol === "https:" &&
                        !url.username &&
                        !url.password
                      )
                        setProductLink({ name: product.name, url: url.href });
                    }
                  }
                  if (!current()) return;
                } catch (error) {
                  output = {
                    status: "error",
                    message:
                      error instanceof ApiError
                        ? error.message
                        : "The command could not be completed.",
                  };
                }
                messages.push({
                  role: "tool",
                  tool_call_id: call.id,
                  content: JSON.stringify(output).slice(0, 8000),
                });
              }
              if (followUpQuestion) {
                reply = followUpQuestion;
                break;
              }
              setState("THINKING");
              setMessage("Mira is finalizing your recommendation…");
            }
            if (!reply)
              throw new Error(
                "Mira could not complete the response. Try a more specific request.",
              );
            history.push({ role: "assistant", content: reply });
            saveTurn(crypto.randomUUID(), "assistant", reply);
            setSubtitle(reply);
            setMessage("Mira is preparing the voice response…");
            if (
              config.provider === "local" &&
              (await speakWithBrowserVoice(reply))
            )
              return;
            const spoken = await endpoint<{
              audio: string;
              mime_type?: string;
            }>("speech", {
              text: reply,
            });
            if (!current() || !audio) return;
            setAudioPlaying(false);
            setReadyToReply(false);
            audio.src = `data:${spoken.mime_type === "audio/wav" ? "audio/wav" : "audio/mpeg"};base64,${spoken.audio}`;
            setState("SPEAKING");
            play();
          } catch (error) {
            if (!current()) return;
            if (handleExpiredSession(error)) return;
            setState("ERROR");
            setReadyToReply(true);
            setMessage(
              error instanceof Error
                ? error.message
                : "The voice turn could not be processed.",
            );
          } finally {
            busy = false;
            turnDeadline = undefined;
          }
        };
        textAction.current = async (text) => {
          if (!current() || busy || stopping || recorder?.state === "recording")
            return;
          await runTurn(text);
        };
        recordAction.current = async () => {
          if (!current() || busy || stopping) return;
          if (recorder?.state === "recording") {
            stopping = true;
            recorder.stop();
            return;
          }
          busy = true;
          setReadyToReply(false);
          setState("CONNECTING");
          setMessage("Opening the microphone…");
          try {
            const input = await acquireMicrophone();
            if (!current()) {
              input.getTracks().forEach((track) => track.stop());
              return;
            }
            stream = input;
            input.getAudioTracks().forEach((track) => {
              track.onended = () =>
                fail(
                  "The microphone was disconnected. Please restart the conversation.",
                );
            });
            const recordings: Blob[] = [];
            const startSegment = () => {
              const next = new MediaRecorder(input, { mimeType: mime });
              const chunks: Blob[] = [];
              recorder = next;
              next.ondataavailable = (event) => {
                if (event.data.size) chunks.push(event.data);
              };
              next.onerror = () =>
                fail("Recording failed. Check your microphone.");
              next.onstop = () => {
                clearTimeout(recordTimer);
                if (!current()) return;
                recordings.push(new Blob(chunks, { type: mime }));
                if (!stopping) {
                  // Keep the microphone stream open across bounded STT segments.
                  startSegment();
                  return;
                }
                stopping = false;
                stopSpeechMonitor?.();
                stopSpeechMonitor = undefined;
                if (!current()) return;
                input.getTracks().forEach((track) => {
                  track.onended = null;
                  track.stop();
                });
                stream = null;
                setRecording(false);
                setMicrophone(false);
                void runTurn(recordings);
              };
              next.start();
              recordTimer = setTimeout(() => {
                if (next.state === "recording") next.stop();
              }, 20000);
            };
            startSegment();
            setPlaybackBlocked(false);
            setRecording(true);
            setMicrophone(true);
            setState("LISTENING");
            setMessage(
              autoSendRef.current
                ? "Listening… Automatically sends after 5 seconds of silence. Select Send message to finish sooner."
                : "Listening… Take pauses freely. Select Send message when you have finished your whole message.",
            );
            if (autoSendRef.current)
              try {
                stopSpeechMonitor = monitorSpeechEnd(input, () => {
                  if (current() && recorder?.state === "recording") {
                    stopping = true;
                    recorder.stop();
                  }
                });
              } catch {
                // Recording and manual send remain available without Web Audio.
                setMessage(
                  "Recording. Select Send message when you finish speaking.",
                );
              }
          } catch (error) {
            fail(
              error instanceof DOMException && error.name === "NotAllowedError"
                ? "Microphone access was denied. Allow it in your browser and try again."
                : "Recording failed. Check your microphone.",
            );
          } finally {
            busy = false;
          }
        };
        setMicrophone(false);
        setTurnMode(true);
        starting.current = false;
        clearTimeout(deadline);
        setState("SPEAKING");
        setMessage(miraGreeting);
        setSubtitle(miraGreeting);
        saveTurn(crypto.randomUUID(), "assistant", miraGreeting);
        history.push({ role: "assistant", content: miraGreeting });
        setGreeting(true);
        if (
          !(
            config.provider === "local" &&
            (await speakWithBrowserVoice(miraGreeting))
          )
        ) {
          const spoken = await endpoint<{ audio: string; mime_type?: string }>(
            "speech",
            { text: miraGreeting },
          );
          if (!current()) return;
          audio.src = `data:${spoken.mime_type === "audio/wav" ? "audio/wav" : "audio/mpeg"};base64,${spoken.audio}`;
          play();
        }
        if (memory?.memory?.current_try_on_job_id)
          watchJob(memory.memory.current_try_on_job_id);
        duration = setTimeout(end, config.max_session_seconds * 1000);
        return;
      }
      stream = await acquireMicrophone();
      if (!current()) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.getAudioTracks().forEach((track) => {
        track.enabled = false;
        track.onended = () =>
          fail(
            "The microphone was disconnected. Reconnect it and start a new conversation.",
          );
      });
      pc = new RTCPeerConnection();
      audio = createPlayer();
      audio.autoplay = true;
      audio.setAttribute("playsinline", "");
      pc.ontrack = (event) => {
        if (current() && audio) {
          audio.srcObject = event.streams[0] || new MediaStream([event.track]);
          play();
        }
      };
      pc.onconnectionstatechange = () => {
        if (
          current() &&
          pc &&
          ["failed", "disconnected", "closed"].includes(pc.connectionState)
        )
          fail(
            "The voice connection was interrupted. Select Talk to VELL to reconnect.",
          );
      };
      stream.getTracks().forEach((track) => pc!.addTrack(track, stream!));
      channel = pc.createDataChannel("oai-events");
      channel.onclose = () => {
        if (current())
          fail("The conversation channel closed. Start a new conversation.");
      };
      channel.onerror = () =>
        fail(
          "The conversation channel encountered an error. Please try again.",
        );
      channel.onopen = () => {
        if (!current()) return;
        ready = true;
        starting.current = false;
        clearTimeout(deadline);
        setState("LISTENING");
        setMessage(notice);
        if (memory?.memory?.current_try_on_job_id)
          watchJob(memory.memory.current_try_on_job_id);
        duration = setTimeout(
          () => {
            if (current()) {
              end();
              setMessage(
                "The conversation ended after 10 minutes. You can start a new one.",
              );
            }
          },
          Math.min(config.max_session_seconds || 600, 600) * 1000,
        );
        setGreeting(true);
        channel?.send(
          JSON.stringify({
            type: "response.create",
            response: {
              instructions:
                "Greet as Mira in English. Ask one missing detail at a time: wardrobe category, male or female, then age. Reuse known answers. Do not ask about or mention colors.",
            },
          }),
        );
      };
      channel.onmessage = (event) => {
        if (
          !current() ||
          typeof event.data !== "string" ||
          event.data.length > 100000
        )
          return;
        let data: RealtimeEvent;
        try {
          data = JSON.parse(event.data);
        } catch {
          return;
        }
        if (!data || typeof data !== "object") return;
        queueMicrotask(flushJobNotifications);
        if (data.type === "error") {
          fail(
            "The Voice AI service returned an error. Check your usage limit or try again.",
          );
          return;
        }
        if (data.type === "input_audio_buffer.speech_started") {
          latestSpokenText = "";
          setGreeting(false);
          userTurn++;
          userSpeaking = true;
          if (responseId && (outputPlaying || responsePending)) {
            interrupted.add(responseId);
            const itemId = responseItems.get(responseId);
            if (itemId)
              setTranscript((rows) =>
                rows.map((row) =>
                  row.id === itemId ? { ...row, interrupted: true } : row,
                ),
              );
          }
          outputPlaying = false;
          setReadyToReply(true);
          setState("LISTENING");
          setSubtitle("");
          // With interrupt_response=true, the WebRTC server cancels output and truncates
          // unplayed audio automatically; do not send a second clear after a new response.
        } else if (data.type === "input_audio_buffer.speech_stopped") {
          userSpeaking = false;
          responsePending = true;
          setState("THINKING");
        } else if (data.type === "response.created") {
          responsePending = true;
          responseId = data.response?.id || "";
          if (!userSpeaking) setState("THINKING");
        } else if (data.type === "output_audio_buffer.started") {
          if (!userSpeaking && !interrupted.has(data.response_id || "")) {
            outputPlaying = true;
            setReadyToReply(false);
            setState("SPEAKING");
          }
        } else if (
          [
            "output_audio_buffer.stopped",
            "output_audio_buffer.cleared",
          ].includes(data.type)
        ) {
          if (data.response_id && responseId && data.response_id !== responseId)
            return;
          outputPlaying = false;
          setGreeting(false);
          setReadyToReply(true);
          setState("LISTENING");
        } else if (
          data.type === "response.output_audio_transcript.delta" &&
          data.item_id &&
          typeof data.delta === "string"
        ) {
          const text = ((drafts.get(data.item_id) || "") + data.delta).slice(
            0,
            12000,
          );
          if (drafts.size < 100 || drafts.has(data.item_id))
            drafts.set(data.item_id, text);
          if (!userSpeaking && !interrupted.has(data.response_id || ""))
            setSubtitle(text);
        } else if (
          data.type === "response.output_audio_transcript.done" &&
          data.item_id &&
          typeof data.transcript === "string"
        ) {
          if (data.response_id)
            responseItems.set(data.response_id, data.item_id);
          const cut = interrupted.has(data.response_id || "");
          saveTurn(data.item_id, "assistant", data.transcript, cut);
          drafts.delete(data.item_id);
          if (!cut && !userSpeaking) setSubtitle(data.transcript);
        } else if (
          data.type ===
            "conversation.item.input_audio_transcription.completed" &&
          data.item_id &&
          typeof data.transcript === "string"
        ) {
          latestSpokenText = data.transcript;
          saveTurn(data.item_id, "user", data.transcript);
        } else if (
          data.type === "conversation.item.input_audio_transcription.failed"
        ) {
          setMessage(
            "Subtitles could not be generated for this turn. The audio connection remains open.",
          );
        } else if (data.type === "response.done") {
          responsePending = false;
          if (data.response?.status === "failed") {
            fail("Voice AI could not generate a response. Please try again.");
            return;
          }
          const toolCalls =
            data.response?.status === "completed" &&
            !interrupted.has(data.response.id)
              ? (data.response.output || [])
                  .filter(
                    (item) =>
                      item.type === "function_call" &&
                      item.call_id &&
                      item.name &&
                      !calls.has(item.call_id),
                  )
                  .slice(0, 8)
              : [];
          if (toolCalls.length && calls.size < 100) {
            toolsWorking = true;
            toolCalls.forEach((call) => calls.add(call.call_id!));
            toolChain = toolChain
              .then(async () => {
                if (!current()) return;
                setState("WORKING");
                for (const call of toolCalls) {
                  if (!current()) return;
                  let result: Record<string, unknown>;
                  try {
                    if (!call.arguments || call.arguments.length > 4096)
                      throw new Error("invalid");
                    if (
                      ["request_try_on", "start_virtual_tryon"].includes(
                        call.name!,
                      ) &&
                      (userTurn === 0 || requestedTryOnTurn === userTurn)
                    ) {
                      result = {
                        status: "blocked",
                        code: "NEW_USER_REQUEST_REQUIRED",
                        message:
                          "Wait for a new explicit user request. Do not retry automatically.",
                      };
                    } else {
                      if (
                        ["request_try_on", "start_virtual_tryon"].includes(
                          call.name!,
                        )
                      )
                        requestedTryOnTurn = userTurn;
                      if (
                        [
                          "select_model",
                          "recommend_outfits",
                          "consult_wardrobe",
                          "replace_garment",
                          "save_outfit",
                        ].includes(call.name!) &&
                        userTurn === 0
                      )
                        throw new ApiError(
                          409,
                          "USER_REQUEST_REQUIRED",
                          "A clear user request is required before running the command.",
                        );
                      const execution = await executeAdvisorTool(
                        call.name!,
                        withSpokenWardrobeCategory(
                          call.name!,
                          JSON.parse(call.arguments),
                          latestSpokenText,
                          styleBrief,
                        ),
                        styleBrief,
                        bridgeRef.current,
                        memory,
                      );
                      if (!current()) return;
                      styleBrief = execution.brief;
                      setBrief(styleBrief);
                      result = execution.result;
                      if (result.command && result.status)
                        setCommandReceipt(
                          commandMessage(result.status, result.next_question),
                        );
                      if (
                        result.status === "link_ready" &&
                        result.product &&
                        typeof result.product === "object"
                      ) {
                        const product = result.product as {
                          name?: string;
                          url?: string;
                        };
                        if (
                          typeof product.url === "string" &&
                          typeof product.name === "string"
                        ) {
                          const url = new URL(product.url);
                          if (
                            url.protocol === "https:" &&
                            !url.username &&
                            !url.password
                          )
                            setProductLink({
                              name: product.name,
                              url: url.href,
                            });
                        }
                      }
                      if (
                        typeof result.job_id === "string" &&
                        ["submitted", "already_running"].includes(
                          String(result.status),
                        )
                      )
                        watchJob(result.job_id);
                    }
                  } catch (error) {
                    if (error instanceof Error) setMessage(error.message);
                    result = {
                      status: "error",
                      code:
                        error instanceof ApiError ? error.code : "TOOL_FAILED",
                      message:
                        error instanceof ApiError
                          ? error.message
                          : "The action was not confirmed. Do not claim success or retry automatically.",
                    };
                  }
                  if (!current() || channel?.readyState !== "open") return;
                  channel.send(
                    JSON.stringify({
                      type: "conversation.item.create",
                      item: {
                        type: "function_call_output",
                        call_id: call.call_id,
                        output: JSON.stringify(result),
                      },
                    }),
                  );
                }
                if (!current()) return;
                toolsWorking = false;
                if (!userSpeaking) {
                  responsePending = true;
                  channel?.send(JSON.stringify({ type: "response.create" }));
                }
                setState(userSpeaking ? "LISTENING" : "THINKING");
              })
              .catch(() =>
                fail(
                  "The advisor tool could not be completed. Please restart the conversation.",
                ),
              );
            return;
          }
          if (!outputPlaying && !userSpeaking) setState("LISTENING");
        }
      };
      const offer = await pc.createOffer();
      if (!current()) return;
      await pc.setLocalDescription(offer);
      const answer = (
        await api<{ sdp: string; type: "answer" }>("/vell/voice/sessions", {
          method: "POST",
          body: json({
            sdp: offer.sdp,
            ...(memory?.memory
              ? { conversation_id: memory.memory.session_id }
              : {}),
          }),
          signal: controller.signal,
        })
      ).data;
      if (!current()) return;
      await pc.setRemoteDescription(answer);
      // LISTENING is entered by data-channel open, never by a successful HTTP response.
      if (!ready) setMessage("Setting up the audio connection…");
    } catch (error) {
      if (handleExpiredSession(error)) return;
      const text =
        error instanceof DOMException && error.name === "NotAllowedError"
          ? "Microphone access was denied. Allow it in your browser and try again."
          : error instanceof Error
            ? error.message
            : "The voice conversation could not be started.";
      fail(text);
    }
  }
  function toggleSpeaker() {
    const on = !speakerRef.current;
    speakerRef.current = on;
    setSpeaker(on);
    session.current?.volume(on);
  }
  return {
    state,
    active,
    microphone,
    speaker,
    subtitle,
    message,
    transcript,
    brief,
    playbackBlocked,
    loginRequired,
    greeting,
    audioPlaying,
    readyToReply,
    productLink,
    commandReceipt,
    start,
    turnMode,
    provider,
    recording,
    autoSend,
    setAutoSend: (enabled: boolean) => {
      autoSendRef.current = enabled;
      setAutoSend(enabled);
    },
    recordTurn: () => recordAction.current?.(),
    sendText: (text: string) => textAction.current?.(text),
    end,
    toggleMicrophone: () => setMicrophone(session.current?.mute() || false),
    toggleSpeaker,
    resumeAudio: () => session.current?.resume(),
  };
}
