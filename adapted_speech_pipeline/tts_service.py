"""Local Piper TTS service for English and Vietnamese."""

from __future__ import annotations

import asyncio
import io
import os
import re
import wave
from pathlib import Path
from typing import Callable, Optional

BASE_DIR = Path(__file__).resolve().parent
VOICE_DIR = Path(os.getenv("PIPER_VOICE_DIR", BASE_DIR / "piper_voices"))

PIPER_VOICE_PATHS = {
    "en": VOICE_DIR / "en_US-lessac-medium.onnx",
    "vi": VOICE_DIR / "vi_VN-vais1000-medium.onnx",
}

_piper_voices = {}


def _load_piper_voice(voice_lang: str):
    if voice_lang not in PIPER_VOICE_PATHS:
        raise ValueError(f"Unsupported Piper language: {voice_lang!r}")

    if voice_lang not in _piper_voices:
        from piper import PiperVoice

        model_path = PIPER_VOICE_PATHS[voice_lang]
        config_path = Path(f"{model_path}.json")

        missing = [
            str(path)
            for path in (model_path, config_path)
            if not path.exists()
        ]
        if missing:
            raise FileNotFoundError(
                "Missing Piper voice file(s):\n- "
                + "\n- ".join(missing)
                + f"\nDownload the voices into: {VOICE_DIR}"
            )

        print(f"Loading Piper voice '{voice_lang}' from {model_path}")
        _piper_voices[voice_lang] = PiperVoice.load(str(model_path))

    return _piper_voices[voice_lang]


def _synthesize_chunk_sync(text: str, voice_lang: str) -> bytes:
    voice = _load_piper_voice(voice_lang)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        voice.synthesize_wav(text, wav_file)

    return buffer.getvalue()


async def synthesize_chunk(text: str, voice_lang: str) -> bytes:
    return await asyncio.to_thread(
        _synthesize_chunk_sync,
        text,
        voice_lang,
    )


def play_audio(audio_bytes: bytes) -> None:
    import simpleaudio as sa

    wave_object = sa.WaveObject.from_wave_file(io.BytesIO(audio_bytes))
    playback = wave_object.play()
    playback.wait_done()


def split_into_chunks(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?,])\s+", text.strip())
    return [part for part in parts if part]


class StreamingTTS:
    def __init__(
        self,
        voice_lang: str,
        mute_mic: Callable[[], None],
        unmute_mic: Callable[[], None],
    ) -> None:
        if voice_lang not in PIPER_VOICE_PATHS:
            raise ValueError(f"Unsupported voice language: {voice_lang!r}")

        self.voice_lang = voice_lang
        self.mute_mic = mute_mic
        self.unmute_mic = unmute_mic
        self._queue: asyncio.Queue[Optional[bytes]] = asyncio.Queue()
        self._worker: Optional[asyncio.Task] = None
        self._speak_lock = asyncio.Lock()

    async def start(self) -> None:
        if self._worker is None or self._worker.done():
            self._worker = asyncio.create_task(self._playback_loop())

    async def speak(self, text: str) -> None:
        chunks = split_into_chunks(text)
        if not chunks:
            return

        await self.start()

        # Keep synthesis order stable when several commits arrive quickly.
        async with self._speak_lock:
            for chunk in chunks:
                audio = await synthesize_chunk(chunk, self.voice_lang)
                await self._queue.put(audio)

    async def wait_until_idle(self) -> None:
        await self._queue.join()

    async def close(self) -> None:
        if self._worker is None:
            return

        await self._queue.put(None)
        await self._worker
        self._worker = None

    async def _playback_loop(self) -> None:
        mic_is_muted = False

        try:
            while True:
                audio = await self._queue.get()
                try:
                    if audio is None:
                        return

                    if not mic_is_muted:
                        self.mute_mic()
                        mic_is_muted = True

                    await asyncio.to_thread(play_audio, audio)

                    # Unmute once all currently queued clips have played.
                    if self._queue.empty() and mic_is_muted:
                        self.unmute_mic()
                        mic_is_muted = False
                finally:
                    self._queue.task_done()
        finally:
            if mic_is_muted:
                self.unmute_mic()
