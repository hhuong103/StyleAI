/** Resource ownership for a single camera + paid video-generation session.
 * No frame synthesis takes place here: the remote stream is the provider output.
 * Dependencies are injectable so lifecycle tests never send camera data or spend credits. */
export type LivePhase = "off" | "camera" | "connecting" | "live" | "error";
export type GarmentReference = { image: Blob; prompt: string };
export type VideoConnection = {
  disconnect(): void;
  setImage(
    image: Blob,
    options: { prompt: string; enhance: boolean },
  ): Promise<void>;
};
export type ConnectCallbacks = {
  remote(stream: MediaStream): void;
  failure(message: string): void;
  quality(value: string): void;
};
export type LiveDependencies = {
  camera(): Promise<MediaStream>;
  connect(
    stream: MediaStream,
    reference: GarmentReference,
    callbacks: ConnectCallbacks,
    signal: AbortSignal,
  ): Promise<VideoConnection>;
};
export type LiveEvents = {
  local(stream: MediaStream | null): void;
  remote(stream: MediaStream | null): void;
  state(phase: LivePhase, message: string): void;
  quality(value: string): void;
  elapsed(seconds: number): void;
};

export class LiveAISession {
  private epoch = 0;
  private source?: MediaStream;
  private output?: MediaStream;
  private connection?: VideoConnection;
  private abort?: AbortController;
  private firstFrameTimer?: ReturnType<typeof setTimeout>;
  private durationTimer?: ReturnType<typeof setInterval>;
  private busy = false;
  private rendered = false;
  private active = false;
  private disposed = false;

  constructor(
    private deps: LiveDependencies,
    private events: LiveEvents,
  ) {}

  async openCamera() {
    if (this.source || this.busy || this.disposed) return;
    this.busy = true;
    const epoch = ++this.epoch;
    this.events.state("off", "Waiting for camera permission…");
    try {
      const stream = await this.deps.camera();
      if (epoch !== this.epoch || this.disposed) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      this.source = stream;
      stream.getVideoTracks().forEach((track) =>
        track.addEventListener("ended", () => {
          if (epoch === this.epoch) this.stop("The camera disconnected.", true);
        }),
      );
      this.events.local(stream);
      this.events.state(
        "camera",
        "Original camera · Video has not been sent to AI",
      );
    } catch {
      if (epoch === this.epoch)
        this.events.state(
          "error",
          "Could not open the camera. Check access permissions and try again.",
        );
    } finally {
      if (epoch === this.epoch) this.busy = false;
    }
  }

  async start(reference: GarmentReference, maxSeconds: number) {
    if (!this.source || this.busy || this.active || this.disposed) return;
    this.active = true;
    this.rendered = false;
    const epoch = this.epoch;
    const abort = new AbortController();
    this.abort = abort;
    this.events.state(
      "connecting",
      "Connecting to AI · Waiting for the first try-on video…",
    );
    this.firstFrameTimer = setTimeout(() => {
      if (!this.rendered && epoch === this.epoch)
        this.stop(
          "No AI video received yet. The session has stopped; check your connection and try again.",
          true,
        );
    }, 45_000);
    const started = Date.now();
    this.durationTimer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - started) / 1000);
      this.events.elapsed(elapsed);
      if (elapsed >= maxSeconds)
        this.stop(
          "The session reached its time limit. Press Open camera to start a new session.",
        );
    }, 1000);
    try {
      const connection = await this.deps.connect(
        this.source,
        reference,
        {
          remote: (stream) => {
            if (epoch !== this.epoch || !this.active) {
              stream.getTracks().forEach((track) => track.stop());
              return;
            }
            if (this.output && this.output !== stream)
              this.output.getTracks().forEach((track) => track.stop());
            this.output = stream;
            this.events.remote(stream);
          },
          failure: (message) => {
            if (epoch === this.epoch && this.active) this.stop(message, true);
          },
          quality: (value) => {
            if (epoch === this.epoch && this.active) this.events.quality(value);
          },
        },
        abort.signal,
      );
      // SDK connect has no AbortSignal: release a late handle immediately.
      // stop() already stops the input tracks and aborts credential requests.
      if (epoch !== this.epoch || !this.active) connection.disconnect();
      else this.connection = connection;
    } catch (error) {
      if (epoch === this.epoch && this.active)
        this.stop(
          error instanceof Error
            ? error.message
            : "Could not connect to Live AI.",
          true,
        );
    }
  }

  markRendered() {
    if (!this.active || !this.output || this.disposed) return;
    this.rendered = true;
    clearTimeout(this.firstFrameTimer);
    this.events.state("live", "Trying on garments with AI video");
  }

  async change(reference: GarmentReference): Promise<boolean> {
    if (!this.connection || this.busy || !this.active) return false;
    const epoch = this.epoch;
    this.busy = true;
    try {
      await this.connection.setImage(reference.image, {
        prompt: reference.prompt,
        enhance: false,
      });
      return epoch === this.epoch && this.active;
    } catch {
      if (epoch === this.epoch)
        this.stop(
          "Could not change the garment. The session has stopped to avoid showing the wrong item.",
          true,
        );
      return false;
    } finally {
      if (epoch === this.epoch) this.busy = false;
    }
  }

  stop(message = "AI stopped and camera turned off.", error = false) {
    ++this.epoch;
    this.active = false;
    this.busy = false;
    this.rendered = false;
    this.abort?.abort();
    this.abort = undefined;
    clearTimeout(this.firstFrameTimer);
    clearInterval(this.durationTimer);
    const connection = this.connection;
    this.connection = undefined;
    try {
      connection?.disconnect();
    } finally {
      this.source?.getTracks().forEach((track) => track.stop());
      this.output?.getTracks().forEach((track) => track.stop());
      this.source = this.output = undefined;
      if (!this.disposed) {
        this.events.local(null);
        this.events.remote(null);
        this.events.quality("");
        this.events.elapsed(0);
        this.events.state(error ? "error" : "off", message);
      }
    }
  }

  dispose() {
    this.disposed = true;
    this.stop();
  }
}
