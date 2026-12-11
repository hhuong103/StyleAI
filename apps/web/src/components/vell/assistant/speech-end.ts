// Wait for actual speech before treating silence as the end of a turn.
export class SpeechEndDetector {
  private speechMs = 0;
  private lastSpeech = 0;
  private previousTime: number | undefined;

  update(level: number, now: number) {
    const elapsed =
      this.previousTime === undefined
        ? 0
        : Math.min(100, now - this.previousTime);
    this.previousTime = now;
    if (level >= 0.018) {
      this.speechMs += elapsed;
      this.lastSpeech = now;
    }
    return this.speechMs >= 250 && now - this.lastSpeech >= 5000;
  }
}

export function monitorSpeechEnd(stream: MediaStream, onEnd: () => void) {
  const context = new AudioContext();
  let source: MediaStreamAudioSourceNode | undefined;
  let timer: ReturnType<typeof setInterval> | undefined;
  const stop = () => {
    clearInterval(timer);
    source?.disconnect();
    void context.close().catch(() => {});
  };
  try {
    source = context.createMediaStreamSource(stream);
    const analyser = context.createAnalyser();
    analyser.fftSize = 2048;
    source.connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    const detector = new SpeechEndDetector();
    void context.resume().catch(stop);
    timer = setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const level = Math.sqrt(
        samples.reduce((sum, value) => sum + value * value, 0) / samples.length,
      );
      if (detector.update(level, performance.now())) {
        stop();
        onEnd();
      }
    }, 50);
    return stop;
  } catch (error) {
    stop();
    throw error;
  }
}
