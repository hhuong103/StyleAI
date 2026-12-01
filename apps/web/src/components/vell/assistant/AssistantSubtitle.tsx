export function AssistantSubtitle({
  text,
  visible,
}: {
  text: string;
  visible: boolean;
}) {
  if (!visible) return null;
  return (
    <div className="assistant-subtitle" aria-live="polite" aria-atomic="true">
      <span>SUBTITLE · MIRA</span>
      <p>{text || "Mira's speech will appear here."}</p>
    </div>
  );
}
