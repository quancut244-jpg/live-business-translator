"""Incremental English↔Vietnamese translation using local NLLB-200."""

from __future__ import annotations

import inspect
import re
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional, Union

NLLB_LANG_CODES = {
    "vi": "vie_Latn",
    "en": "eng_Latn",
}

_NLLB_MODEL_NAME = "facebook/nllb-200-distilled-600M"
_tokenizer = None
_model = None
_device = None

CallbackResult = Union[None, Awaitable[None]]


def _load_nllb():
    global _tokenizer, _model, _device

    if _model is None:
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        if torch.cuda.is_available():
            _device = "cuda"
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            _device = "mps"  # Apple Silicon acceleration when supported
        else:
            _device = "cpu"

        print(f"Loading {_NLLB_MODEL_NAME} on {_device}...")
        _tokenizer = AutoTokenizer.from_pretrained(_NLLB_MODEL_NAME)
        _model = AutoModelForSeq2SeqLM.from_pretrained(_NLLB_MODEL_NAME)
        _model.to(_device)
        _model.eval()

    return _tokenizer, _model


def translate_text(text: str, source_lang: str, target_lang: str) -> str:
    import torch

    if source_lang not in NLLB_LANG_CODES:
        raise ValueError(f"Unsupported source language: {source_lang!r}")
    if target_lang not in NLLB_LANG_CODES:
        raise ValueError(f"Unsupported target language: {target_lang!r}")
    if source_lang == target_lang:
        return text

    tokenizer, model = _load_nllb()
    tokenizer.src_lang = NLLB_LANG_CODES[source_lang]

    inputs = tokenizer(text, return_tensors="pt").to(_device)
    forced_bos_token_id = tokenizer.convert_tokens_to_ids(
        NLLB_LANG_CODES[target_lang]
    )

    with torch.no_grad():
        generated_tokens = model.generate(
            **inputs,
            forced_bos_token_id=forced_bos_token_id,
            max_new_tokens=128,
        )

    return tokenizer.batch_decode(
        generated_tokens,
        skip_special_tokens=True,
    )[0]


CLAUSE_BOUNDARY = re.compile(r"[.!?,]\s*$")


def find_commit_index(buffer: str) -> Optional[int]:
    match = CLAUSE_BOUNDARY.search(buffer)
    return match.end() if match else None


def _run_callback(result: CallbackResult) -> None:
    """Schedule an async callback when already inside an event loop."""
    if not inspect.isawaitable(result):
        return

    import asyncio

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError as exc:
        raise RuntimeError(
            "An async callback requires a running asyncio event loop."
        ) from exc

    loop.create_task(result)


@dataclass
class IncrementalTranslator:
    source_lang: str
    target_lang: str
    on_preview: Callable[[str], CallbackResult]
    on_committed: Callable[[str, str], CallbackResult]
    enable_live_preview: bool = False
    pause_timeout_sec: float = 1.0

    _buffer: str = ""
    _last_partial_time: float = field(default_factory=time.monotonic)

    def on_asr_partial(self, text: str, is_final: bool) -> None:
        """Receive the complete current ASR utterance."""
        self._buffer = text
        self._last_partial_time = time.monotonic()

        if is_final:
            self._commit(self._buffer)
            self._buffer = ""
            return

        commit_idx = find_commit_index(self._buffer)
        if commit_idx is not None:
            committed_text = self._buffer[:commit_idx]
            self._buffer = self._buffer[commit_idx:]
            self._commit(committed_text)
            return

        # NLLB preview calls are expensive on CPU, so they are optional.
        if self.enable_live_preview and self._buffer.strip():
            preview = translate_text(
                self._buffer,
                self.source_lang,
                self.target_lang,
            )
            _run_callback(self.on_preview(preview))

    def flush_if_paused(self) -> bool:
        """Commit buffered text after the caller detects/checks a pause."""
        if not self._buffer.strip():
            return False

        elapsed = time.monotonic() - self._last_partial_time
        if elapsed < self.pause_timeout_sec:
            return False

        self._commit(self._buffer)
        self._buffer = ""
        return True

    def flush(self) -> None:
        """Force the remaining buffered text to commit."""
        self._commit(self._buffer)
        self._buffer = ""

    def _commit(self, text: str) -> None:
        text = text.strip()
        if not text:
            return

        translated = translate_text(
            text,
            self.source_lang,
            self.target_lang,
        )
        _run_callback(self.on_committed(text, translated))
