export type AssistantState =
  | "IDLE"
  | "CONNECTING"
  | "LISTENING"
  | "THINKING"
  | "SPEAKING"
  | "WORKING"
  | "ERROR"
  | "DISCONNECTED";
export const statusLabels: Record<AssistantState, string> = {
  IDLE: "Ready",
  CONNECTING: "Connecting",
  LISTENING: "Waiting for you",
  THINKING: "Thinking",
  SPEAKING: "Speaking",
  WORKING: "Working",
  ERROR: "Error",
  DISCONNECTED: "Conversation ended",
};
export function AssistantStatus({
  state,
  microphone,
}: {
  state: AssistantState;
  microphone: boolean;
}) {
  return (
    <div className="assistant-status" role="status">
      <i data-status={state} />
      {statusLabels[state]}
      {state === "LISTENING" &&
        (microphone ? " · Microphone on" : " · Microphone off")}
    </div>
  );
}
