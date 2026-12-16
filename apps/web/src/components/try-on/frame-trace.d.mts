export interface FrameTrace {
  event(step: string, id?: number, details?: Record<string, unknown>): boolean;
  stop(): unknown;
  download(): unknown;
}
export function createFrameTrace(options: {video: HTMLVideoElement | null; runId: string}): FrameTrace;
