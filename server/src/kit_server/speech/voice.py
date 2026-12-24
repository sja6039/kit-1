"""Text to speech for Kit's spoken replies (PRD F-5): Kokoro (the default) or Piper, on the
server's CPU.

The app sends one sentence or short answer at a time to POST /speak, so speech can start
after the first sentence instead of the whole answer. Kit's answers are full of units ("220 Ω",
"0.1 µF", "14 mA"), which a voice model reads badly or not at all, so `speakable` spells them
out first.

Nothing here stores or logs the text or the audio (CLAUDE.md rule 2).
"""

import hashlib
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
from urllib.request import urlopen

import numpy as np

logger = logging.getLogger(__name__)

# One /speak call is a sentence or a short answer; this is a generous ceiling.
MAX_SPEAK_CHARACTERS = 2000
# Piper's threads. One sentence uses little more than this; the rest of the CPU stays free for
# /track and the rest of the server.
MAX_VOICE_THREADS = 2

# Kokoro (Apache 2.0): voices are named "kokoro:<voice>", like "kokoro:af_heart". The int8 model
# is the one Sam picked the voice on; checksums pin the exact release files.
KOKORO_PREFIX = "kokoro:"
KOKORO_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_MODEL = "kokoro-v1.0.int8.onnx"
KOKORO_VOICES = "voices-v1.0.bin"
KOKORO_SHA256 = {
    KOKORO_MODEL: "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    KOKORO_VOICES: "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
KOKORO_SAMPLE_RATE = 24_000
# Kokoro is about 6 times the work of Piper per sentence, so it gets the container's 4 cores.
MAX_KOKORO_THREADS = 4
# A voice's first letter is its accent: a = American, b = British.
_KOKORO_LANGUAGES = {"a": "en-us", "b": "en-gb"}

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
    voice: str  # "kokoro:af_heart", or a Piper voice name like "en_US-lessac-medium"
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


def kokoro_language(voice: str) -> str:
    """The pronunciation a Kokoro voice was trained for, from its first letter."""
    language = _KOKORO_LANGUAGES.get(voice[:1])
    if language is None:
        raise ValueError(f"{voice!r} isn't an English Kokoro voice (af_, am_, bf_ or bm_)")
    return language


def fetch_file(url: str, path: Path, sha256: str) -> None:
    """Download `url` to `path` unless it's already there with the right checksum.

    The download goes to a temporary file first, so a failed one never leaves a partial file
    that looks finished, and a file whose checksum differs is refused.
    """
    if path.exists() and _sha256(path) == sha256:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    logger.info("downloading %s", path.name)
    with urlopen(url, timeout=60) as response, partial.open("wb") as out:  # noqa: S310  # https, pinned
        while chunk := response.read(1 << 20):
            out.write(chunk)
    got = _sha256(partial)
    if got != sha256:
        partial.unlink()
        raise RuntimeError(f"{path.name} downloaded with checksum {got}, expected {sha256}")
    partial.replace(path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def to_pcm16(audio: Any) -> bytes:
    """Float samples (-1 to 1) as 16-bit little-endian PCM, clipped."""
    samples = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    return (samples * 32767).astype("<i2").tobytes()


class KokoroVoiceModel:
    """VoiceModel backed by Kokoro. The model and voices download on first start (about 120 MB)."""

    def __init__(self, config: VoiceConfig) -> None:
        # Imported here so tests that never load a voice don't pay for onnxruntime.
        import onnxruntime  # pyright: ignore[reportMissingTypeStubs]  # publishes no stubs
        from kokoro_onnx import Kokoro

        # Kokoro's phonemizer logs a harmless "words count mismatch" for every sentence.
        logging.getLogger("phonemizer").setLevel(logging.ERROR)
        started = time.perf_counter()
        self._voice = config.voice.removeprefix(KOKORO_PREFIX)
        self._language = kokoro_language(self._voice)
        folder = config.model_dir / "kokoro"
        for name, sha256 in KOKORO_SHA256.items():
            fetch_file(KOKORO_RELEASE + name, folder / name, sha256)
        # A set thread count, as for Piper: onnxruntime's default pins threads to CPUs, which
        # an LXC container refuses (see Gotchas in docs/kit-1-design.md).
        options: Any = onnxruntime.SessionOptions()  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        options.intra_op_num_threads = min(os.process_cpu_count() or 1, MAX_KOKORO_THREADS)
        options.inter_op_num_threads = 1
        session = onnxruntime.InferenceSession(
            str(folder / KOKORO_MODEL), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._kokoro = Kokoro.from_session(session, str(folder / KOKORO_VOICES))  # pyright: ignore[reportUnknownMemberType]  # an untyped dict parameter we don't use
        if self._voice not in self._kokoro.get_voices():
            raise ValueError(f"Kokoro has no voice {self._voice!r}")
        # The first synthesis sets up the phonemizer; do it now rather than on Sam's first answer.
        self._kokoro.create("Ready.", voice=self._voice, lang=self._language)
        logger.info("voice kokoro:%s ready in %.1fs", self._voice, time.perf_counter() - started)

    @property
    def sample_rate(self) -> int:
        return KOKORO_SAMPLE_RATE

    def pcm(self, text: str) -> Iterable[bytes]:
        audio, rate = self._kokoro.create(text, voice=self._voice, lang=self._language)
        if rate != KOKORO_SAMPLE_RATE:
            raise RuntimeError(f"Kokoro returned {rate} Hz, expected {KOKORO_SAMPLE_RATE}")
        yield to_pcm16(audio)


def load_voice_model(config: VoiceConfig) -> VoiceModel:
    """Kokoro for "kokoro:<voice>" names, Piper for the rest."""
    if config.voice.startswith(KOKORO_PREFIX):
        return KokoroVoiceModel(config)
    return PiperVoiceModel(config)
