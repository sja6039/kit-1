"""Speech to text: turns the question Sam spoke into text with Whisper.

The model runs through faster-whisper (CTranslate2) on the Titan Xp in the Kit container,
or on the CPU for development. It loads once at startup; each question is one call.

Nothing here stores or logs audio or transcripts (CLAUDE.md rule 2).
"""

import io
import logging
import threading
import time
import wave
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

import numpy as np
import numpy.typing as npt

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16_000

# Shorter than this can't hold a word; skip the model (a tap of the hotkey).
MIN_SPEECH_SECONDS = 0.3

# Whisper's own test for a segment that is really silence: it thinks there's probably no
# speech AND it isn't confident in the words. Either alone throws away quiet real speech.
NO_SPEECH_PROBABILITY = 0.6
LOW_CONFIDENCE_LOGPROB = -1.0

# Words Kit hears a lot that Whisper might otherwise mishear ("Kid", "E S P 32"). Kept short:
# a long prompt can leak into transcripts of unclear audio.
VOCABULARY_PROMPT = (
    "Kit, resistor, capacitor, LED, Arduino, ESP32, breadboard, multimeter, datasheet, ohms."
)

# English only for now (PRD); Whisper is faster and more accurate when it doesn't guess.
LANGUAGE = "en"
BEAM_SIZE = 5


class SpeechSegment(Protocol):
    """One stretch of transcribed speech, as faster-whisper returns it."""

    @property
    def text(self) -> str: ...
    @property
    def no_speech_prob(self) -> float: ...
    @property
    def avg_logprob(self) -> float: ...


class SpeechModel(Protocol):
    """Turns 16 kHz mono float audio into segments. Tests use a fake."""

    def segments(self, audio: npt.NDArray[np.float32]) -> Iterable[SpeechSegment]: ...


class WhisperTranscriber:
    """The server's transcriber: WAV bytes in, the spoken text out ("" if nobody spoke)."""

    def __init__(self, model: SpeechModel) -> None:
        self._model = model
        # One question at a time on the GPU keeps memory use flat; questions are seconds apart.
        self._lock = threading.Lock()

    def transcribe(self, wav: bytes) -> str:
        audio = decode_wav(wav)
        seconds = len(audio) / SAMPLE_RATE
        if seconds < MIN_SPEECH_SECONDS:
            return ""
        started = time.perf_counter()
        with self._lock:
            kept = [s.text for s in self._model.segments(audio) if not _is_silence(s)]
        # Timing and counts only, never the words.
        logger.info(
            "transcribed audio=%.1fs in %.2fs segments=%d",
            seconds,
            time.perf_counter() - started,
            len(kept),
        )
        return " ".join(text.strip() for text in kept if text.strip())


def _is_silence(segment: SpeechSegment) -> bool:
    return (
        segment.no_speech_prob > NO_SPEECH_PROBABILITY
        and segment.avg_logprob < LOW_CONFIDENCE_LOGPROB
    )


def decode_wav(wav: bytes) -> npt.NDArray[np.float32]:
    """16-bit PCM WAV bytes to floats in [-1, 1). The format was checked in api/uploads.py."""
    with wave.open(io.BytesIO(wav), "rb") as reader:
        frames = reader.readframes(reader.getnframes())
    samples = np.frombuffer(frames, dtype="<i2")
    return (samples.astype(np.float32) / 32768.0).astype(np.float32)


@dataclass(frozen=True)
class WhisperConfig:
    model: str  # a faster-whisper model name, like "large-v3", or a local folder
    device: str  # "cuda", "cpu" or "auto" (the GPU if there is one)
    compute_type: str  # "int8", "float32", ...; Pascal has no fast float16
    model_dir: Path  # where downloaded models are kept between restarts


class FasterWhisperModel:
    """SpeechModel backed by faster-whisper. Loading downloads the model on first use."""

    def __init__(self, config: WhisperConfig) -> None:
        # Imported here so tests and tools that never load a model don't pay for CTranslate2.
        # Neither library ships type stubs; the untyped calls stay inside this class.
        import ctranslate2  # pyright: ignore[reportMissingTypeStubs]
        from faster_whisper import WhisperModel  # pyright: ignore[reportMissingTypeStubs]

        device = config.device
        if device == "auto":
            gpu_count = cast(
                "Callable[[], int]",
                ctranslate2.get_cuda_device_count,  # pyright: ignore[reportUnknownMemberType]
            )
            device = "cuda" if gpu_count() > 0 else "cpu"
        config.model_dir.mkdir(parents=True, exist_ok=True)
        logger.info(
            "loading Whisper model=%s device=%s compute_type=%s (the first start downloads it)",
            config.model,
            device,
            config.compute_type,
        )
        started = time.perf_counter()
        self._model = WhisperModel(
            config.model,
            device=device,
            compute_type=config.compute_type,
            download_root=str(config.model_dir),
        )
        logger.info("Whisper ready in %.1fs", time.perf_counter() - started)

    def segments(self, audio: npt.NDArray[np.float32]) -> Iterable[SpeechSegment]:
        segments, _info = self._model.transcribe(  # pyright: ignore[reportUnknownMemberType]
            audio,
            language=LANGUAGE,
            beam_size=BEAM_SIZE,
            # Silero voice detection drops the silence around the question before Whisper
            # sees it; Whisper tends to invent words ("Thank you.") in pure silence.
            vad_filter=True,
            # One question per call, so there is no earlier text to condition on.
            condition_on_previous_text=False,
            initial_prompt=VOCABULARY_PROMPT,
        )
        # A generator: decoding happens as it's consumed, inside the caller's lock.
        return segments
