"""Connect streaming ASR output to NLLB translation and Piper speech."""

from __future__ import annotations

import asyncio

from speech.translation_service import IncrementalTranslator
from speech.tts_service import StreamingTTS


class SpeechPipeline:
    def __init__(self, source_lang: str, target_lang: str) -> None:
        self.mic_muted = False

        self.tts = StreamingTTS(
            voice_lang=target_lang,
            mute_mic=self._mute_mic,
            unmute_mic=self._unmute_mic,
        )

        self.translator = IncrementalTranslator(
            source_lang=source_lang,
            target_lang=target_lang,
            on_preview=self._on_preview,
            on_committed=self._on_committed,
            enable_live_preview=False,
        )

    def _mute_mic(self) -> None:
        self.mic_muted = True
        print(">> microphone muted")
        # Replace this state change with your real microphone/VAD control.

    def _unmute_mic(self) -> None:
        self.mic_muted = False
        print(">> microphone unmuted")

    def _on_preview(self, translated_text: str) -> None:
        print(f"[preview] {translated_text}")
        # Send this to your frontend/WebSocket when available.

    async def _on_committed(
        self,
        original_text: str,
        translated_text: str,
    ) -> None:
        print(f"[original]   {original_text}")
        print(f"[translated] {translated_text}")
        await self.tts.speak(translated_text)

    def receive_asr(self, text: str, is_final: bool) -> None:
        """Call this from your ASR callback."""
        if self.mic_muted:
            return
        self.translator.on_asr_partial(text, is_final)

    async def close(self) -> None:
        self.translator.flush()
        await self.tts.wait_until_idle()
        await self.tts.close()


async def demo() -> None:
    pipeline = SpeechPipeline(source_lang="vi", target_lang="en")

    samples = [
        ("Tôi", False),
        ("Tôi cần", False),
        ("Tôi cần báo cáo", False),
        ("Tôi cần báo cáo trước thứ sáu.", True),
    ]

    for text, is_final in samples:
        pipeline.receive_asr(text, is_final)
        await asyncio.sleep(0.3)

    await pipeline.close()


if __name__ == "__main__":
    asyncio.run(demo())
