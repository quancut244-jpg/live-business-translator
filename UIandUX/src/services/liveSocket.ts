export type LanguageHint = "auto" | "en" | "vi";

export type LiveSocketEvent = {
  type: string;
  chunk_number?: number;
  text?: string;
  source_text?: string;
  translated_text?: string;
  detected_language?: string | null;
  language_probability?: number | null;
  source_language?: string;
  target_language?: string;
  code?: string;
  message?: string;
};

type LiveSocketOptions = {
  languageHint: LanguageHint;
  audioFormat?: "webm" | "wav" | "mp3" | "m4a" | "ogg";
  speakTranslation?: boolean;
  onEvent: (event: LiveSocketEvent) => void;
  onOpen?: () => void;
  onClose?: () => void;
  onError?: (message: string) => void;
};

const WS_BASE_URL =
  import.meta.env.VITE_BACKEND_WS_URL ??
  "wss://live-business-translator-production.up.railway.app";

export class LiveTranslationSocket {
  private socket: WebSocket | null = null;

  connect(options: LiveSocketOptions): Promise<void> {
    if (this.socket?.readyState === WebSocket.OPEN) {
      return Promise.resolve();
    }

    const params = new URLSearchParams({
      language_hint: options.languageHint,
      audio_format: options.audioFormat ?? "webm",
      speak_translation: String(
        options.speakTranslation ?? false
      ),
    });

    const socketUrl =
      `${WS_BASE_URL}/ws/live?${params.toString()}`;

    return new Promise((resolve, reject) => {
      const socket = new WebSocket(socketUrl);

      socket.binaryType = "arraybuffer";
      this.socket = socket;

      socket.onopen = () => {
        options.onOpen?.();
        resolve();
      };

      socket.onmessage = (message) => {
        try {
          const event = JSON.parse(
            String(message.data)
          ) as LiveSocketEvent;

          options.onEvent(event);
        } catch {
          options.onError?.(
            "The backend returned an unreadable WebSocket message."
          );
        }
      };

      socket.onerror = () => {
        const errorMessage =
          "Could not connect to the live translation backend.";

        options.onError?.(errorMessage);
        reject(new Error(errorMessage));
      };

      socket.onclose = () => {
        options.onClose?.();
      };
    });
  }

  isOpen(): boolean {
    return (
      this.socket?.readyState === WebSocket.OPEN
    );
  }

  sendAudio(blob: Blob): void {
    if (!this.isOpen()) {
      throw new Error(
        "The live translation connection is not open."
      );
    }

    this.socket?.send(blob);
  }

  setLanguage(
    languageHint: LanguageHint
  ): void {
    if (!this.isOpen()) {
      return;
    }

    this.socket?.send(
      JSON.stringify({
        type: "set_language",
        language_hint: languageHint,
      })
    );
  }

  ping(): void {
    if (this.isOpen()) {
      this.socket?.send(
        JSON.stringify({
          type: "ping",
        })
      );
    }
  }

  close(): void {
    if (!this.socket) {
      return;
    }

    if (
      this.socket.readyState === WebSocket.OPEN
    ) {
      this.socket.send(
        JSON.stringify({
          type: "stop",
        })
      );
    }

    this.socket.close();
    this.socket = null;
  }
}