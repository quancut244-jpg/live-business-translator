"""Reusable streaming text-to-speech service using Piper."""

from __future__ import annotations

import asyncio
import io
import os
import re
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Callable, Optional


# --------------------------------------------------
# Piper voice paths
# --------------------------------------------------

SPEECH_DIR = Path(__file__).resolve().parent
VOICE_DIR = SPEECH_DIR / "piper_voices"

PIPER_VOICE_PATHS = {
    "en": VOICE_DIR / "en_US-lessac-medium.onnx",
    "vi": VOICE_DIR / "vi_VN-vais1000-medium.onnx",
}


# Loaded once and reused.
_piper_voices: dict[str, object] = {}


# Special queue marker used only when the service closes.
_CLOSE_SENTINEL = object()


def _load_piper_voice(voice_lang: str):
    """
    Load and cache one Piper voice per language.
    """

    if voice_lang not in PIPER_VOICE_PATHS:
        raise ValueError(
            f"Unsupported Piper language: {voice_lang}"
        )

    model_path = PIPER_VOICE_PATHS[voice_lang]
    config_path = Path(f"{model_path}.json")

    if not model_path.exists():
        raise FileNotFoundError(
            f"Piper model not found: {model_path}"
        )

    if not config_path.exists():
        raise FileNotFoundError(
            f"Piper config not found: {config_path}"
        )

    if voice_lang not in _piper_voices:
        from piper import PiperVoice

        print(
            f"Loading Piper voice "
            f"'{voice_lang}' from {model_path}"
        )

        _piper_voices[voice_lang] = PiperVoice.load(
            str(model_path)
        )

    return _piper_voices[voice_lang]


def _synthesize_chunk_sync(
    text: str,
    voice_lang: str,
) -> bytes:
    """
    Synthesize one text chunk into WAV bytes.
    """

    voice = _load_piper_voice(voice_lang)
    audio_buffer = io.BytesIO()

    with wave.open(audio_buffer, "wb") as wav_file:
        voice.synthesize_wav(
            text,
            wav_file
        )

    return audio_buffer.getvalue()


async def synthesize_chunk(
    text: str,
    voice_lang: str,
) -> bytes:
    """
    Run Piper synthesis in a worker thread.
    """

    return await asyncio.to_thread(
        _synthesize_chunk_sync,
        text,
        voice_lang
    )


def play_audio(audio_bytes: bytes) -> None:
    """
    Play WAV bytes on macOS using Apple's built-in afplay.

    The temporary WAV file is deleted after playback.
    """

    temporary_path: Optional[str] = None

    try:
        with tempfile.NamedTemporaryFile(
            suffix=".wav",
            delete=False
        ) as temporary_file:
            temporary_file.write(audio_bytes)
            temporary_file.flush()
            temporary_path = temporary_file.name

        result = subprocess.run(
            ["afplay", temporary_path],
            check=False,
            capture_output=True,
            text=True
        )

        if result.returncode != 0:
            error_message = (
                result.stderr.strip()
                or "afplay failed without an error message"
            )

            raise RuntimeError(
                f"Audio playback failed: {error_message}"
            )

    finally:
        if temporary_path:
            try:
                os.remove(temporary_path)
            except OSError:
                pass


def split_into_chunks(text: str) -> list[str]:
    """
    Split long text at normal clause boundaries.
    """

    cleaned = text.strip()

    if not cleaned:
        return []

    parts = re.split(
        r"(?<=[.!?,])\s+",
        cleaned
    )

    return [
        part.strip()
        for part in parts
        if part.strip()
    ]


class StreamingTTS:
    """
    Reusable Piper synthesis and playback service.

    The playback worker remains alive across multiple API requests.
    It stops only when close() is explicitly called.
    """

    def __init__(
        self,
        voice_lang: str,
        mute_mic: Callable[[], None],
        unmute_mic: Callable[[], None],
    ) -> None:
        if voice_lang not in PIPER_VOICE_PATHS:
            raise ValueError(
                f"Unsupported voice language: {voice_lang}"
            )

        self.voice_lang = voice_lang
        self.mute_mic = mute_mic
        self.unmute_mic = unmute_mic

        self._playback_queue: asyncio.Queue = (
            asyncio.Queue()
        )

        self._playback_task: Optional[
            asyncio.Task
        ] = None

        self._closed = False
        self._start_lock = asyncio.Lock()
        self._speak_lock = asyncio.Lock()

    async def _ensure_worker(self) -> None:
        """
        Start the persistent playback worker once.
        """

        if self._closed:
            raise RuntimeError(
                "StreamingTTS has already been closed."
            )

        async with self._start_lock:
            if (
                self._playback_task is None
                or self._playback_task.done()
            ):
                self._playback_task = (
                    asyncio.create_task(
                        self._playback_loop()
                    )
                )

    async def speak(self, text: str) -> None:
        """
        Synthesize and play one complete utterance.

        The method returns after playback finishes,
        while the service remains reusable.
        """

        chunks = split_into_chunks(text)

        if not chunks:
            return

        await self._ensure_worker()

        async with self._speak_lock:
            loop = asyncio.get_running_loop()
            utterance_finished = loop.create_future()

            for chunk in chunks:
                audio = await synthesize_chunk(
                    chunk,
                    self.voice_lang
                )

                await self._playback_queue.put(
                    (
                        "audio",
                        audio,
                        utterance_finished
                    )
                )

            await self._playback_queue.put(
                (
                    "utterance_end",
                    None,
                    utterance_finished
                )
            )

            await utterance_finished

    async def _playback_loop(self) -> None:
        """
        Persistent playback consumer.
        """

        while True:
            item = await self._playback_queue.get()

            try:
                if item is _CLOSE_SENTINEL:
                    return

                (
                    item_type,
                    payload,
                    utterance_finished
                ) = item

                if item_type == "audio":
                    self.mute_mic()

                    try:
                        await asyncio.to_thread(
                            play_audio,
                            payload
                        )

                    finally:
                        self.unmute_mic()

                elif item_type == "utterance_end":
                    if not utterance_finished.done():
                        utterance_finished.set_result(
                            None
                        )

            except Exception as error:
                if (
                    item is not _CLOSE_SENTINEL
                    and isinstance(item, tuple)
                    and len(item) == 3
                ):
                    utterance_finished = item[2]

                    if not utterance_finished.done():
                        utterance_finished.set_exception(
                            error
                        )

                # Keep the worker alive for future requests.
                print(
                    f"TTS playback error: {error}"
                )

            finally:
                self._playback_queue.task_done()

    async def wait_until_idle(self) -> None:
        """
        Wait until all queued playback finishes.
        """

        await self._playback_queue.join()

    async def close(self) -> None:
        """
        Finish queued playback and stop the worker.
        """

        if self._closed:
            return

        self._closed = True

        if self._playback_task is None:
            return

        await self.wait_until_idle()

        await self._playback_queue.put(
            _CLOSE_SENTINEL
        )

        await self._playback_task
        self._playback_task = None