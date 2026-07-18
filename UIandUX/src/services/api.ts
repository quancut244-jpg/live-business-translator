const API_URL = "http://127.0.0.1:8000";

export interface BackendAudioData {
  transcript: string;
  translation: string;
  detected_language: string | null;
  language_probability: number | null;
  speech_detected: boolean;
  source_language: string | null;
  target_language: string | null;
}

export interface UploadAudioResponse {
  request_id: string;
  status: string;
  data: BackendAudioData;
}

export async function uploadAudio(
  audioBlob: Blob,
  languageHint: "auto" | "en" | "vi" = "auto",
  speakTranslation = true
): Promise<UploadAudioResponse> {
  const formData = new FormData();

  formData.append(
    "file",
    audioBlob,
    "recording.webm"
  );

  const url =
    `${API_URL}/upload-audio` +
    `?language_hint=${languageHint}` +
    `&speak_translation=${speakTranslation}`;

  const response = await fetch(url, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    let message = `Audio upload failed with status ${response.status}.`;

    try {
      const errorBody = await response.json();

      message =
        errorBody?.detail?.message ??
        errorBody?.message ??
        message;
    } catch {
      // Keep the fallback message.
    }

    throw new Error(message);
  }

  return response.json() as Promise<UploadAudioResponse>;
}