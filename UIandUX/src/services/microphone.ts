export type AudioChunkHandler = (audioBlob: Blob) => void | Promise<void>;

function getSupportedWebmMimeType(): string {
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
  ];

  for (const mimeType of candidates) {
    if (MediaRecorder.isTypeSupported(mimeType)) {
      return mimeType;
    }
  }

  throw new Error(
    "This browser cannot create WebM microphone audio. Use Chrome, Edge, or Opera.",
  );
}

export class ContinuousMicrophone {
  private stream: MediaStream | null = null;
  private recorder: MediaRecorder | null = null;
  private timerId: number | null = null;
  private running = false;
  private enabled = true;
  private chunkDurationMs = 2000;
  private onChunk: AudioChunkHandler | null = null;

  async start(
    onChunk: AudioChunkHandler,
    chunkDurationMs = 3000,
  ): Promise<void> {
    if (this.running) {
      return;
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("This browser does not support microphone access.");
    }

    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });

    this.onChunk = onChunk;
    this.chunkDurationMs = chunkDurationMs;
    this.running = true;
    this.recordNextChunk();
  }

  setEnabled(enabled: boolean): void {
    this.enabled = enabled;

    this.stream?.getAudioTracks().forEach((track) => {
      track.enabled = enabled;
    });
  }

  isRunning(): boolean {
    return this.running;
  }

  stop(): void {
    this.running = false;

    if (this.timerId !== null) {
      window.clearTimeout(this.timerId);
      this.timerId = null;
    }

    if (this.recorder && this.recorder.state !== "inactive") {
      this.recorder.stop();
    }

    this.recorder = null;
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
  }

  private recordNextChunk(): void {
    if (!this.running || !this.stream) {
      return;
    }

    const mimeType = getSupportedWebmMimeType();
    const recorder = new MediaRecorder(this.stream, { mimeType });
    const chunks: BlobPart[] = [];
    this.recorder = recorder;

    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        chunks.push(event.data);
      }
    };

    recorder.onerror = () => {
      this.stop();
    };

    recorder.onstop = async () => {
      this.timerId = null;

      if (this.running && this.enabled && chunks.length > 0) {
        const blob = new Blob(chunks, { type: mimeType });

        if (blob.size > 0) {
          await this.onChunk?.(blob);
        }
      }

      if (this.running) {
        this.recordNextChunk();
      }
    };

    recorder.start();

    this.timerId = window.setTimeout(() => {
      if (recorder.state !== "inactive") {
        recorder.stop();
      }
    }, this.chunkDurationMs);
  }
}
