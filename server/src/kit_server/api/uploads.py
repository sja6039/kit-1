"""Checks on the files the app uploads with a question. Pure functions: bytes in, verdict out."""

import io
import wave
from enum import StrEnum

# Whisper works on 16 kHz mono, so the app records in exactly that format (16-bit samples)
# and the server never has to resample.
AUDIO_SAMPLE_RATE = 16_000
AUDIO_CHANNELS = 1
AUDIO_SAMPLE_WIDTH_BYTES = 2

# 60 seconds is far longer than any question; a stuck hotkey shouldn't send minutes of audio.
MAX_AUDIO_SECONDS = 60

# The largest valid upload: 60 s of 16 kHz 16-bit mono, plus room for the WAV header.
MAX_AUDIO_BYTES = MAX_AUDIO_SECONDS * AUDIO_SAMPLE_RATE * AUDIO_SAMPLE_WIDTH_BYTES + 4096

# 10 MB comfortably holds a 4K JPEG or PNG frame from a webcam.
MAX_IMAGE_BYTES = 10 * 1024 * 1024


class AudioUnreadableError(ValueError):
    """The bytes aren't a WAV file we can decode."""


class AudioFormatError(ValueError):
    """A readable WAV, but not 16 kHz, mono, 16-bit. The message says what it is instead."""


class AudioTooLongError(ValueError):
    """Longer than MAX_AUDIO_SECONDS."""


def check_wav(data: bytes) -> None:
    """Accept a 16 kHz, mono, 16-bit WAV of at most MAX_AUDIO_SECONDS; raise otherwise."""
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            channels = wav.getnchannels()
            rate = wav.getframerate()
            width = wav.getsampwidth()
            frames = wav.getnframes()
    except (wave.Error, EOFError) as error:
        raise AudioUnreadableError(str(error)) from None

    if (channels, rate, width) != (AUDIO_CHANNELS, AUDIO_SAMPLE_RATE, AUDIO_SAMPLE_WIDTH_BYTES):
        raise AudioFormatError(
            f"audio must be 16 kHz, mono, 16-bit WAV; got {rate} Hz, {channels} channel(s), "
            f"{width * 8}-bit"
        )
    if frames / rate > MAX_AUDIO_SECONDS:
        raise AudioTooLongError(f"audio must be at most {MAX_AUDIO_SECONDS} seconds")


class ImageKind(StrEnum):
    JPEG = "image/jpeg"
    PNG = "image/png"


# File signatures ("magic numbers") from the JPEG and PNG specs.
_JPEG_START = b"\xff\xd8\xff"
_PNG_START = b"\x89PNG\r\n\x1a\n"


def image_kind(data: bytes) -> ImageKind | None:
    """JPEG or PNG by file signature, or None if it's neither.

    This only checks the signature, cheaply, before any work. Full decoding (and catching a
    corrupt body) happens in vision/frames.py, just before the frame goes to Claude.
    """
    if data.startswith(_JPEG_START):
        return ImageKind.JPEG
    if data.startswith(_PNG_START):
        return ImageKind.PNG
    return None
