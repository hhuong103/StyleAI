export function AssistantSpeechBubble({
  message,
  error = false,
}: {
  message: string;
  error?: boolean;
}) {
  return (
    <p className="assistant-bubble" role={error ? "alert" : undefined}>
      {message}
    </p>
  );
}
