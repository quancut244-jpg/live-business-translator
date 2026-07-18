"""
Application configuration.

Every constant used throughout the backend
should live here.
"""

from pathlib import Path


# ----------------------------
# Directories
# ----------------------------

BASE_DIR = Path(__file__).resolve().parent

UPLOAD_DIR = BASE_DIR.parent / "uploads"


# ----------------------------
# Whisper
# ----------------------------

WHISPER_MODEL = "small"

WHISPER_DEVICE = "cpu"

WHISPER_COMPUTE_TYPE = "int8"

DEFAULT_BEAM_SIZE = 5


# ----------------------------
# Upload limits
# ----------------------------

MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024


# ----------------------------
# Supported formats
# ----------------------------

ALLOWED_EXTENSIONS = {
    ".webm",
    ".mp4",
    ".wav",
    ".mp3",
    ".ogg",
    ".m4a"
}


ALLOWED_EXTENSIONS = {
    ".wav",
    ".mp3",
    ".m4a",
    ".mp4",
    ".webm",
    ".ogg",
    ".mov",
}


# ----------------------------
# Supported languages
# ----------------------------

SUPPORTED_LANGUAGE_HINTS = {
    "auto",
    "en",
    "vi"
}