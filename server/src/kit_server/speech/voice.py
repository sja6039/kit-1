"""Text to speech for Kit's spoken replies (PRD F-5), with Piper on the server's CPU.

The app sends one sentence or short answer at a time to POST /speak, so speech can start
after the first sentence instead of the whole answer. Kit's answers are full of units ("220 Ω",
"0.1 µF", "14 mA"), which a voice model reads badly or not at all, so `speakable` spells them
out first.

Nothing here stores or logs the text or the audio (CLAUDE.md rule 2).
"""

import io
import json
import logging
import os
import re
import threading
import time
import wave
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)

# One /speak call is a sentence or a short answer; this is a generous ceiling.
MAX_SPEAK_CHARACTERS = 2000
# Piper's threads. One sentence uses little more than this; the rest of the CPU stays free for
# /track and the rest of the server.
MAX_VOICE_THREADS = 2

# Units after a number, longest first so "kΩ" wins over "Ω" and "mAh" over "mA".
# (singular, plural)
_UNITS: dict[str, tuple[str, str]] = {
    "MΩ": ("megohm", "megohms"),
    "kΩ": ("kilohm", "kilohms"),
    "Ω": ("ohm", "ohms"),
    "µF": ("microfarad", "microfarads"),
    "μF": ("microfarad", "microfarads"),  # Greek mu, which looks the same as the micro sign
    "uF": ("microfarad", "microfarads"),
    "nF": ("nanofarad", "nanofarads"),
    "pF": ("picofarad", "picofarads"),
    "mAh": ("milliamp hour", "milliamp hours"),
    "mA": ("milliamp", "milliamps"),
    "µA": ("microamp", "microamps"),
    "μA": ("microamp", "microamps"),
    "uA": ("microamp", "microamps"),
    "A": ("amp", "amps"),
    "kV": ("kilovolt", "kilovolts"),
    "mV": ("millivolt", "millivolts"),
    "V": ("volt", "volts"),
    "mW": ("milliwatt", "milliwatts"),
    "W": ("watt", "watts"),
    "MHz": ("megahertz", "megahertz"),
    "kHz": ("kilohertz", "kilohertz"),
    "Hz": ("hertz", "hertz"),
    "°C": ("degree Celsius", "degrees Celsius"),
    "°F": ("degree Fahrenheit", "degrees Fahrenheit"),
    "mm": ("millimetre", "millimetres"),
    "ms": ("millisecond", "milliseconds"),
}
_UNIT_AFTER_NUMBER = re.compile(
    # The number must stand alone: in "2N2222A" the "2222A" is part of a part number.
    r"(?<![A-Za-z0-9.])(?P<number>\d+(?:\.\d+)?)\s?(?P<unit>"
    + "|".join(re.escape(unit) for unit in sorted(_UNITS, key=len, reverse=True))
    + r")(?![A-Za-z0-9])"
)
_SYMBOLS = {
    "≈": " about ",
    "~": " about ",
    "±": " plus or minus ",
    "\u00d7": " times ",  # the multiplication sign
    "÷": " divided by ",
    "→": " to ",
    "Ω": " ohms ",  # one not after a number, as in "the Ω symbol"
}


def speakable(text: str) -> str:
    """Kit's answer as a voice should read it: units spelled out, symbols in words."""

    def spell(match: re.Match[str]) -> str:
        number = match["number"]
        singular, plural = _UNITS[match["unit"]]
        return f"{number} {singular if number == '1' else plural}"

    spoken = _UNIT_AFTER_NUMBER.sub(spell, text)
    for symbol, words in _SYMBOLS.items():
        spoken = spoken.replace(symbol, words)
    return re.sub(r"\s+", " ", spoken).strip()


class VoiceModel(Protocol):
    """Turns text into 16-bit mono PCM at `sample_rate`. Tests use a fake."""

    @property
    def sample_rate(self) -> int: ...

    def pcm(self, text: str) -> Iterable[bytes]: ...


class Speaker:
    """The server's speaker: text in, a WAV file out."""

    def __init__(self, model: VoiceModel) -> None:
        self._model = model
        # One synthesis at a time keeps CPU use predictable alongside Whisper.
        self._lock = threading.Lock()

    def speak(self, text: str) -> bytes:
        spoken = speakable(text)
        started = time.perf_counter()
        with self._lock:
            audio = b"".join(self._model.pcm(spoken))
        seconds = len(audio) / 2 / self._model.sample_rate
        # Lengths and timing only, never the words.
        logger.info(
            "spoke characters=%d audio=%.1fs in %.2fs",
            len(spoken),
            seconds,
            time.perf_counter() - started,
        )
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(self._model.sample_rate)
            writer.writeframes(audio)
        return buffer.getvalue()


@dataclass(frozen=True)
class VoiceConfig:
    voice: str  # a Piper voice name, like "en_US-lessac-medium"
    model_dir: Path  # where downloaded voices are kept between restarts


class PiperVoiceModel:
    """VoiceModel backed by Piper. The voice downloads on first start (about 60 MB)."""

    def __init__(self, config: VoiceConfig) -> None:
        # Imported here so tests that never load a voice don't pay for onnxruntime.
        import onnxruntime  # pyright: ignore[reportMissingTypeStubs]  # publishes no stubs
        from piper_tts import PiperVoice
        from piper_tts.config import PiperConfig
        from piper_tts.download_voices import download_voice

        folder = config.model_dir / "piper"
        folder.mkdir(parents=True, exist_ok=True)
        started = time.perf_counter()
        name = config.voice
        if not (folder / f"{name}.onnx").exists():
            logger.info("downloading Piper voice %s", name)
            name = download_voice(name, folder)
        model = folder / f"{name}.onnx"
        # Built here rather than with PiperVoice.load, which always uses onnxruntime's default
        # options. Those pin each worker thread to a CPU, which an LXC container refuses, so the
        # log fills with "pthread_setaffinity_np failed". A set thread count skips the pinning.
        options: Any = onnxruntime.SessionOptions()  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        options.intra_op_num_threads = min(os.process_cpu_count() or 1, MAX_VOICE_THREADS)
        options.inter_op_num_threads = 1
        self._voice = PiperVoice(
            session=onnxruntime.InferenceSession(
                str(model), sess_options=options, providers=["CPUExecutionProvider"]
            ),
            config=PiperConfig.from_dict(
                json.loads(model.with_name(f"{name}.onnx.json").read_text(encoding="utf-8"))
            ),
            # Piper otherwise fetches extra resources into the current folder, which in the
            # Docker image is read-only for the server.
            download_dir=folder,
        )
        logger.info("voice %s ready in %.1fs", name, time.perf_counter() - started)

    @property
    def sample_rate(self) -> int:
        return self._voice.config.sample_rate

    def pcm(self, text: str) -> Iterable[bytes]:
        # Piper yields one chunk per sentence.
        for chunk in self._voice.synthesize(text):
            yield chunk.audio_int16_bytes
