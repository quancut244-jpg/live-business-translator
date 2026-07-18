from fastapi import (
    FastAPI,
    UploadFile,
    File,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect
)
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app.config import (
    UPLOAD_DIR,
    MAX_FILE_SIZE_BYTES,
    ALLOWED_EXTENSIONS,
    SUPPORTED_LANGUAGE_HINTS,
    WHISPER_MODEL
)

from app.services.speech_to_text import transcribe_audio

from app.validators.audio_validator import (
    get_audio_extension,
    validate_audio_metadata,
    validate_file_size,
    validate_language_hint
)

from speech.translation_service import translate_text
from speech.tts_service import StreamingTTS

import asyncio
import json
import logging
import time
import uuid


# --------------------------------------------------
# FastAPI application
# --------------------------------------------------

app = FastAPI(
    title="Live Business Translator API",
    description=(
        "Backend service for local speech-to-text, "
        "English and Vietnamese translation, "
        "Piper text-to-speech, timestamps, "
        "silence filtering, and performance metadata."
    ),
    version="0.7.0"
)


# --------------------------------------------------
# CORS
# --------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# Logging
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | %(levelname)s | "
        "%(name)s | %(message)s"
    )
)

logger = logging.getLogger(
    "live-business-translator"
)


# --------------------------------------------------
# Application setup
# --------------------------------------------------

UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# Whisper is computationally expensive.
# Only one transcription runs at a time.
transcription_lock = asyncio.Lock()


# NLLB is also computationally expensive.
# Only one translation runs at a time.
translation_lock = asyncio.Lock()


def mute_microphone() -> None:
    """
    Placeholder microphone-muting callback.

    Later, this can be connected to the frontend,
    microphone recorder, or VAD state.
    """

    logger.info(
        "Microphone muted during translated speech playback"
    )


def unmute_microphone() -> None:
    """
    Placeholder microphone-unmuting callback.
    """

    logger.info(
        "Microphone unmuted after translated speech playback"
    )


# One Piper service for each output language.
tts_services = {
    "en": StreamingTTS(
        voice_lang="en",
        mute_mic=mute_microphone,
        unmute_mic=unmute_microphone
    ),

    "vi": StreamingTTS(
        voice_lang="vi",
        mute_mic=mute_microphone,
        unmute_mic=unmute_microphone
    )
}


# --------------------------------------------------
# Application shutdown
# --------------------------------------------------

@app.on_event("shutdown")
async def shutdown_speech_services():
    """
    Stop Piper playback workers cleanly when
    the FastAPI backend shuts down.
    """

    for tts_service in tts_services.values():
        await tts_service.wait_until_idle()
        await tts_service.close()


# --------------------------------------------------
# Basic routes
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "service": "Live Business Translator API",
        "version": "0.7.0",
        "status": "running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",

        "speech_to_text": (
            "faster-whisper-local"
        ),

        "translation": (
            "nllb-200-local"
        ),

        "text_to_speech": (
            "piper-local"
        ),

        "model": WHISPER_MODEL,

        "supported_languages": [
            "en",
            "vi"
        ]
    }


@app.get("/config")
def get_config():
    """
    Return public backend configuration.
    """

    return {
        "max_file_size_mb": round(
            MAX_FILE_SIZE_BYTES
            / (1024 * 1024)
        ),

        "allowed_extensions": sorted(
            ALLOWED_EXTENSIONS
        ),

        "recommended_chunk_seconds": 5,

        "supported_language_hints": sorted(
            SUPPORTED_LANGUAGE_HINTS
        ),

        "translation_directions": [
            "en-to-vi",
            "vi-to-en"
        ],

        "response_fields": {
            "transcript": (
                "Complete transcription text"
            ),

            "translation": (
                "Translated English or Vietnamese text"
            ),

            "source_language": (
                "Language used as translation input"
            ),

            "target_language": (
                "Language produced by translation"
            ),

            "detected_language": (
                "Language detected by Faster-Whisper"
            ),

            "language_probability": (
                "Language detection confidence"
            ),

            "speech_detected": (
                "Whether useful speech was found"
            ),

            "segments": (
                "Timed transcription segments"
            ),

            "audio_duration_seconds": (
                "Total uploaded audio duration"
            ),

            "speech_duration_seconds": (
                "Duration containing detected speech"
            ),

            "speech_ratio": (
                "Detected speech duration divided "
                "by total audio duration"
            ),

            "transcription_time_ms": (
                "Time spent running Faster-Whisper"
            ),

            "translation_time_ms": (
                "Time spent running NLLB translation"
            ),

            "queue_wait_ms": (
                "Time spent waiting for the "
                "transcription lock"
            ),

            "total_request_time_ms": (
                "Total API request processing time"
            ),

            "real_time_factor": (
                "Transcription time divided by "
                "audio duration"
            )
        }
    }


# --------------------------------------------------
# Audio transcription and translation route
# --------------------------------------------------

@app.post("/upload-audio")
async def upload_audio(
    file: UploadFile = File(...),

    language_hint: str = Query(
        default="auto",
        description=(
            "Language mode: auto, en, or vi. "
            "Vietnamese audio is translated to English. "
            "English audio is translated to Vietnamese."
        )
    ),

    speak_translation: bool = Query(
        default=True,
        description=(
            "Whether Piper should play the translated "
            "speech through the backend computer."
        )
    )
):
    """
    Validate an uploaded audio file, save it temporarily,
    transcribe it with Faster-Whisper, translate it with
    NLLB, optionally speak it using Piper, return the
    results, and remove the temporary file.
    """

    request_started_at = time.perf_counter()
    request_id = uuid.uuid4().hex

    original_filename = (
        file.filename
        or "microphone-recording.webm"
    )

    extension = get_audio_extension(
        original_filename
    )

    validate_language_hint(
        language_hint
    )

    validate_audio_metadata(
        file,
        extension
    )

    saved_filename = (
        f"{request_id}{extension}"
    )

    file_path = (
        UPLOAD_DIR / saved_filename
    )

    logger.info(
        (
            "Request %s started: "
            "filename=%s content_type=%s"
        ),
        request_id,
        original_filename,
        file.content_type
    )

    try:
        file_size = 0

        # Save the upload in one-megabyte pieces.
        with open(file_path, "wb") as buffer:
            while True:
                chunk = await file.read(
                    1024 * 1024
                )

                if not chunk:
                    break

                file_size += len(chunk)

                if file_size > MAX_FILE_SIZE_BYTES:
                    validate_file_size(
                        file_size
                    )

                buffer.write(chunk)

        # Reject empty uploads.
        validate_file_size(
            file_size
        )

        whisper_language_hint = (
            None
            if language_hint == "auto"
            else language_hint
        )

        queue_started_at = (
            time.perf_counter()
        )

        # --------------------------------------------------
        # Speech-to-text
        # --------------------------------------------------

        async with transcription_lock:
            queue_wait_ms = round(
                (
                    time.perf_counter()
                    - queue_started_at
                ) * 1000,
                2
            )

            logger.info(
                (
                    "Request %s entered "
                    "transcription queue "
                    "after %.2f ms"
                ),
                request_id,
                queue_wait_ms
            )

            transcription_result = (
                await run_in_threadpool(
                    transcribe_audio,
                    str(file_path),
                    whisper_language_hint
                )
            )

        transcript = (
            transcription_result.get(
                "transcript",
                ""
            ).strip()
        )

        speech_detected = (
            transcription_result.get(
                "speech_detected",
                bool(transcript)
            )
        )

        detected_language = (
            transcription_result.get(
                "detected_language"
            )
        )

        # --------------------------------------------------
        # Choose translation direction
        # --------------------------------------------------

        source_language = None
        target_language = None
        translated_text = ""
        translation_time_ms = None

        if speech_detected and transcript:
            if language_hint in {"en", "vi"}:
                source_language = language_hint

            elif detected_language in {"en", "vi"}:
                source_language = detected_language

            if source_language == "vi":
                target_language = "en"

            elif source_language == "en":
                target_language = "vi"

        # --------------------------------------------------
        # Translation
        # --------------------------------------------------

        if (
            source_language is not None
            and target_language is not None
        ):
            translation_started_at = (
                time.perf_counter()
            )

            async with translation_lock:
                translated_text = (
                    await run_in_threadpool(
                        translate_text,
                        transcript,
                        source_language,
                        target_language
                    )
                )

            translation_time_ms = round(
                (
                    time.perf_counter()
                    - translation_started_at
                ) * 1000,
                2
            )

            logger.info(
                (
                    "Request %s translated: "
                    "%s -> %s"
                ),
                request_id,
                source_language,
                target_language
            )

            # Piper speaks the translated text.
            if (
                speak_translation
                and translated_text
            ):
                await tts_services[
                    target_language
                ].speak(
                    translated_text
                )

        response_status = (
            "success"
            if speech_detected and transcript
            else "no_speech"
        )

        total_request_time_ms = round(
            (
                time.perf_counter()
                - request_started_at
            ) * 1000,
            2
        )

        logger.info(
            (
                "Request %s completed: "
                "status=%s language=%s "
                "total_time_ms=%.2f"
            ),
            request_id,
            response_status,
            detected_language,
            total_request_time_ms
        )

        return {
            "request_id": request_id,

            "status": response_status,

            "data": {
                "transcript": transcript,

                "translation": translated_text,

                "source_language": (
                    source_language
                ),

                "target_language": (
                    target_language
                ),

                "detected_language": (
                    detected_language
                ),

                "language_probability": (
                    transcription_result.get(
                        "language_probability"
                    )
                ),

                "speech_detected": (
                    speech_detected
                ),

                "translation_spoken": (
                    bool(
                        speak_translation
                        and translated_text
                    )
                ),

                "segments": (
                    transcription_result.get(
                        "segments",
                        []
                    )
                )
            },

            "meta": {
                "filename": (
                    original_filename
                ),

                "content_type": (
                    file.content_type
                ),

                "file_size_bytes": (
                    file_size
                ),

                "language_hint": (
                    language_hint
                ),

                "audio_duration_seconds": (
                    transcription_result.get(
                        "audio_duration_seconds"
                    )
                ),

                "speech_duration_seconds": (
                    transcription_result.get(
                        "speech_duration_seconds"
                    )
                ),

                "speech_ratio": (
                    transcription_result.get(
                        "speech_ratio"
                    )
                ),

                "average_segment_log_probability": (
                    transcription_result.get(
                        "average_segment_log_probability"
                    )
                ),

                "transcription_time_ms": (
                    transcription_result.get(
                        "processing_time_ms"
                    )
                ),

                "translation_time_ms": (
                    translation_time_ms
                ),

                "queue_wait_ms": (
                    queue_wait_ms
                ),

                "total_request_time_ms": (
                    total_request_time_ms
                ),

                "real_time_factor": (
                    transcription_result.get(
                        "real_time_factor"
                    )
                )
            }
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception(
            (
                "Request %s failed "
                "during audio processing"
            ),
            request_id
        )

        raise HTTPException(
            status_code=500,
            detail={
                "code": (
                    "audio_processing_failed"
                ),

                "message": (
                    "The backend could not transcribe, "
                    "translate, or speak the uploaded audio."
                ),

                "request_id": request_id
            }
        )

    finally:
        await file.close()

        if file_path.exists():
            try:
                file_path.unlink()

            except OSError:
                logger.exception(
                    (
                        "Could not delete temporary "
                        "file for request %s"
                    ),
                    request_id
                )


# --------------------------------------------------
# Live chunked ASR + translation WebSocket
# --------------------------------------------------

LIVE_AUDIO_EXTENSIONS = {
    "webm": ".webm",
    "wav": ".wav",
    "mp3": ".mp3",
    "m4a": ".m4a",
    "ogg": ".ogg",
}


@app.websocket("/ws/live")
async def live_translate(websocket: WebSocket):
    """
    Receive short, self-contained microphone recordings over WebSocket.

    Recommended client behavior:
    - Record approximately 1.5 to 2.5 seconds.
    - Stop the MediaRecorder so the Blob is a complete audio file.
    - Send that Blob as one binary WebSocket message.
    - Immediately begin recording the next chunk.

    Query parameters:
    - language_hint: auto, en, or vi
    - audio_format: webm, wav, mp3, m4a, or ogg
    - speak_translation: true or false

    Events returned:
    - ready
    - transcript
    - translation
    - no_speech
    - error
    - session_ended
    """

    await websocket.accept()

    language_hint = websocket.query_params.get(
        "language_hint",
        "auto"
    ).lower()

    audio_format = websocket.query_params.get(
        "audio_format",
        "webm"
    ).lower()

    speak_translation = (
        websocket.query_params.get(
            "speak_translation",
            "false"
        ).lower()
        in {"1", "true", "yes"}
    )

    if language_hint not in {"auto", "en", "vi"}:
        await websocket.send_json({
            "type": "error",
            "code": "invalid_language_hint",
            "message": (
                "language_hint must be auto, en, or vi."
            )
        })
        await websocket.close(code=1008)
        return

    if audio_format not in LIVE_AUDIO_EXTENSIONS:
        await websocket.send_json({
            "type": "error",
            "code": "invalid_audio_format",
            "message": (
                "audio_format must be webm, wav, "
                "mp3, m4a, or ogg."
            )
        })
        await websocket.close(code=1008)
        return

    extension = LIVE_AUDIO_EXTENSIONS[
        audio_format
    ]

    await websocket.send_json({
        "type": "ready",
        "message": "Live translation connection ready.",
        "language_hint": language_hint,
        "audio_format": audio_format,
        "speak_translation": speak_translation
    })

    chunk_number = 0

    try:
        while True:
            message = await websocket.receive()

            if message["type"] == "websocket.disconnect":
                break

            text_message = message.get("text")

            if text_message is not None:
                try:
                    command = json.loads(
                        text_message
                    )
                except json.JSONDecodeError:
                    command = {
                        "type": text_message
                    }

                command_type = command.get(
                    "type"
                )

                if command_type == "stop":
                    await websocket.send_json({
                        "type": "session_ended",
                        "chunks_processed": chunk_number
                    })
                    await websocket.close()
                    return

                if command_type == "set_language":
                    requested_language = str(
                        command.get("language_hint", "auto")
                    ).lower()

                    if requested_language not in {"auto", "en", "vi"}:
                        await websocket.send_json({
                            "type": "error",
                            "code": "invalid_language_hint",
                            "message": (
                                "language_hint must be auto, en, or vi."
                            )
                        })
                        continue

                    language_hint = requested_language

                    await websocket.send_json({
                        "type": "language_changed",
                        "language_hint": language_hint
                    })
                    continue

                if command_type == "ping":
                    await websocket.send_json({
                        "type": "pong"
                    })
                    continue

                await websocket.send_json({
                    "type": "error",
                    "code": "unknown_command",
                    "message": (
                        "Supported commands are set_language, "
                        "ping, and stop."
                    )
                })
                continue

            audio_bytes = message.get("bytes")

            if not audio_bytes:
                await websocket.send_json({
                    "type": "error",
                    "code": "empty_audio_chunk",
                    "message": (
                        "The received audio chunk was empty."
                    )
                })
                continue

            chunk_number += 1
            chunk_id = uuid.uuid4().hex

            chunk_path = (
                UPLOAD_DIR
                / f"live-{chunk_id}{extension}"
            )

            try:
                chunk_path.write_bytes(
                    audio_bytes
                )

                whisper_language_hint = (
                    None
                    if language_hint == "auto"
                    else language_hint
                )

                chunk_started_at = (
                    time.perf_counter()
                )

                await websocket.send_json({
                    "type": "transcribing",
                    "chunk_number": chunk_number
                })

                async with transcription_lock:
                    transcription_result = (
                        await run_in_threadpool(
                            transcribe_audio,
                            str(chunk_path),
                            whisper_language_hint
                        )
                    )

                transcript = (
                    transcription_result.get(
                        "transcript",
                        ""
                    ).strip()
                )

                speech_detected = (
                    transcription_result.get(
                        "speech_detected",
                        bool(transcript)
                    )
                )

                detected_language = (
                    transcription_result.get(
                        "detected_language"
                    )
                )

                if not speech_detected or not transcript:
                    await websocket.send_json({
                        "type": "no_speech",
                        "chunk_number": chunk_number,
                        "detected_language": detected_language
                    })
                    continue

                await websocket.send_json({
                    "type": "transcript",
                    "chunk_number": chunk_number,
                    "text": transcript,
                    "is_final": True,
                    "detected_language": detected_language,
                    "language_probability": (
                        transcription_result.get(
                            "language_probability"
                        )
                    ),
                    "segments": (
                        transcription_result.get(
                            "segments",
                            []
                        )
                    )
                })

                source_language = (
                    language_hint
                    if language_hint in {"en", "vi"}
                    else detected_language
                )

                if source_language == "vi":
                    target_language = "en"
                elif source_language == "en":
                    target_language = "vi"
                else:
                    await websocket.send_json({
                        "type": "error",
                        "code": "unsupported_detected_language",
                        "chunk_number": chunk_number,
                        "message": (
                            "The detected language was not "
                            "English or Vietnamese."
                        )
                    })
                    continue

                translation_started_at = (
                    time.perf_counter()
                )

                await websocket.send_json({
                    "type": "translating",
                    "chunk_number": chunk_number,
                    "source_language": source_language,
                    "target_language": target_language
                })

                async with translation_lock:
                    translated_text = (
                        await run_in_threadpool(
                            translate_text,
                            transcript,
                            source_language,
                            target_language
                        )
                    )

                translation_time_ms = round(
                    (
                        time.perf_counter()
                        - translation_started_at
                    ) * 1000,
                    2
                )

                await websocket.send_json({
                    "type": "translation",
                    "chunk_number": chunk_number,
                    "source_text": transcript,
                    "translated_text": translated_text,
                    "source_language": source_language,
                    "target_language": target_language,
                    "translation_time_ms": (
                        translation_time_ms
                    ),
                    "total_chunk_time_ms": round(
                        (
                            time.perf_counter()
                            - chunk_started_at
                        ) * 1000,
                        2
                    )
                })

                if (
                    speak_translation
                    and translated_text
                ):
                    try:
                        await tts_services[
                            target_language
                        ].speak(
                            translated_text
                        )

                        await websocket.send_json({
                            "type": "speech_complete",
                            "chunk_number": chunk_number,
                            "target_language": (
                                target_language
                            )
                        })

                    except Exception as error:
                        logger.exception(
                            "Live TTS failed for chunk %s",
                            chunk_number
                        )

                        await websocket.send_json({
                            "type": "error",
                            "code": "tts_failed",
                            "chunk_number": chunk_number,
                            "message": str(error)
                        })

            except Exception as error:
                logger.exception(
                    "Live chunk %s failed",
                    chunk_number
                )

                await websocket.send_json({
                    "type": "error",
                    "code": "live_chunk_failed",
                    "chunk_number": chunk_number,
                    "message": str(error)
                })

            finally:
                if chunk_path.exists():
                    try:
                        chunk_path.unlink()
                    except OSError:
                        logger.exception(
                            "Could not remove live chunk %s",
                            chunk_path
                        )

    except WebSocketDisconnect:
        logger.info(
            "Live WebSocket disconnected after %s chunks",
            chunk_number
        )
