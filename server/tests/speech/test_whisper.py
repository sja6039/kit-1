import io
import os
import wave
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pytest

from kit_server.speech.whisper import (
    SAMPLE_RATE,
    FasterWhisperModel,
    SpeechSegment,
    WhisperConfig,
    WhisperTranscriber,
    decode_wav,
)

FIXTURES = Path(__file__).parent / "fixtures"


def make_wav(samples: npt.NDArray[np.int16]) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(SAMPLE_RATE)
        writer.writeframes(samples.astype("<i2").tobytes())
    return buffer.getvalue()


def silence(seconds: float) -> bytes:
    return make_wav(np.zeros(int(seconds * SAMPLE_RATE), dtype=np.int16))


@dataclass(frozen=True)
class Segment:
    text: str
    no_speech_prob: float = 0.01
    avg_logprob: float = -0.2


@dataclass
class FakeModel:
    returns: list[Segment] = field(default_factory=list[Segment])
    heard: list[npt.NDArray[np.float32]] = field(default_factory=list[npt.NDArray[np.float32]])

    def segments(self, audio: npt.NDArray[np.float32]) -> Iterable[SpeechSegment]:
        self.heard.append(audio)
        return iter(self.returns)


def test_joins_the_segments_into_one_question() -> None:
    model = FakeModel([Segment(" Kit, what's"), Segment(" Ohm's law? ")])
    assert WhisperTranscriber(model).transcribe(silence(1)) == "Kit, what's Ohm's law?"


def test_hands_the_model_16khz_floats() -> None:
    model = FakeModel([Segment("hi")])
    WhisperTranscriber(model).transcribe(silence(2))
    [audio] = model.heard
    assert audio.dtype == np.float32
    assert len(audio) == 2 * SAMPLE_RATE


def test_drops_segments_whisper_thinks_are_silence() -> None:
    model = FakeModel(
        [
            Segment(" Thank you.", no_speech_prob=0.9, avg_logprob=-1.4),
            Segment(" Which pin is ground?"),
        ]
    )
    assert WhisperTranscriber(model).transcribe(silence(1)) == "Which pin is ground?"


def test_keeps_quiet_speech_whisper_is_confident_about() -> None:
    # High no-speech probability alone isn't enough to throw words away.
    model = FakeModel([Segment(" Is this cap backwards?", no_speech_prob=0.8, avg_logprob=-0.3)])
    assert WhisperTranscriber(model).transcribe(silence(1)) == "Is this cap backwards?"


def test_nothing_heard_is_an_empty_transcript() -> None:
    assert WhisperTranscriber(FakeModel([])).transcribe(silence(1)) == ""


def test_a_tap_of_the_hotkey_skips_the_model() -> None:
    model = FakeModel([Segment("should not be used")])
    assert WhisperTranscriber(model).transcribe(silence(0.1)) == ""
    assert model.heard == []


def test_decode_wav_scales_16_bit_samples_to_plus_minus_one() -> None:
    audio = decode_wav(make_wav(np.array([0, 16384, -32768, 32767], dtype=np.int16)))
    assert audio.tolist() == pytest.approx([0.0, 0.5, -1.0, 32767 / 32768])


# Opt-in: loads a real model (downloaded on first run). In CI and normal runs this is skipped.
# Example: KIT_TEST_WHISPER_MODEL=base.en uv run pytest tests/speech
REAL_MODEL = os.environ.get("KIT_TEST_WHISPER_MODEL", "")
needs_real_model = pytest.mark.skipif(not REAL_MODEL, reason="set KIT_TEST_WHISPER_MODEL")


@pytest.fixture(scope="module")
def real_transcriber() -> WhisperTranscriber:
    config = WhisperConfig(
        model=REAL_MODEL,
        device=os.environ.get("KIT_TEST_WHISPER_DEVICE", "auto"),
        compute_type=os.environ.get("KIT_TEST_WHISPER_COMPUTE_TYPE", "int8"),
        model_dir=Path(os.environ.get("KIT_MODEL_DIR", "data/models")),
    )
    return WhisperTranscriber(FasterWhisperModel(config))


@needs_real_model
def test_real_model_transcribes_the_test_clip(real_transcriber: WhisperTranscriber) -> None:
    text = real_transcriber.transcribe((FIXTURES / "question.wav").read_bytes()).lower()
    for word in ("kit", "resistor", "red", "led", "volts"):
        assert word in text


@needs_real_model
def test_real_model_hears_nothing_in_silence(real_transcriber: WhisperTranscriber) -> None:
    assert real_transcriber.transcribe(silence(3)) == ""


@needs_real_model
def test_real_model_hears_nothing_in_quiet_hiss(real_transcriber: WhisperTranscriber) -> None:
    hiss = np.random.default_rng(7).normal(0, 200, 3 * SAMPLE_RATE).astype(np.int16)
    assert real_transcriber.transcribe(make_wav(hiss)) == ""
