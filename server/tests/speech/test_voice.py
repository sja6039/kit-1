import io
import os
import wave
from collections.abc import Iterable
from pathlib import Path

import pytest

from kit_server.speech.voice import PiperVoiceModel, Speaker, VoiceConfig, speakable


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Use a 220 Ω resistor.", "Use a 220 ohms resistor."),
        ("A 10kΩ pull-up.", "A 10 kilohms pull-up."),
        ("0.1 µF and 100 nF", "0.1 microfarads and 100 nanofarads"),
        ("0.1 μF (Greek mu) or 10uF", "0.1 microfarads (Greek mu) or 10 microfarads"),
        ("about 14 mA, at most 20mA", "about 14 milliamps, at most 20 milliamps"),
        ("5 V in, 3.3V out, 1 V drop", "5 volts in, 3.3 volts out, 1 volt drop"),
        ("1.5 A and 2000 mAh", "1.5 amps and 2000 milliamp hours"),
        ("3.5 W of heat", "3.5 watts of heat"),
        ("the tip is 350 °C", "the tip is 350 degrees Celsius"),
        ("16 MHz crystal, 1 kHz tone", "16 megahertz crystal, 1 kilohertz tone"),
        ("≈ 3 V ± 5%", "about 3 volts plus or minus 5%"),
        ("3 V \u00f7 0.02 A", "3 volts divided by 0.02 amps"),
    ],
)
def test_speakable_spells_out_units(text: str, spoken: str) -> None:
    assert speakable(text) == spoken


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Pin A0 is analog.", "Pin A0 is analog."),  # "A" not after a number
        ("The 555 timer.", "The 555 timer."),  # a number on its own
        ("Use the 5V pin.", "Use the 5 volts pin."),
    ],
)
def test_speakable_leaves_other_text_alone(text: str, spoken: str) -> None:
    assert speakable(text) == spoken


def test_speakable_doesnt_split_part_numbers() -> None:
    # "2N2222A" and "LM7805" must not become "2N2222 amps"; units need a word boundary.
    assert speakable("A 2N2222A and an LM7805.") == "A 2N2222A and an LM7805."


class FakeVoice:
    sample_rate = 22050

    def __init__(self) -> None:
        self.heard: list[str] = []

    def pcm(self, text: str) -> Iterable[bytes]:
        self.heard.append(text)
        yield b"\x00\x00" * 100
        yield b"\x01\x00" * 50


def test_speaker_returns_a_wav_of_what_the_voice_made() -> None:
    voice = FakeVoice()
    wav = Speaker(voice).speak("Use a 220 Ω resistor.")

    assert voice.heard == ["Use a 220 ohms resistor."]
    with wave.open(io.BytesIO(wav)) as reader:
        assert (reader.getnchannels(), reader.getsampwidth()) == (1, 2)
        assert reader.getframerate() == 22050
        assert reader.getnframes() == 150


# Opt-in: downloads a real Piper voice (about 60 MB) on first run. Skipped in CI.
# Example: KIT_TEST_VOICE=en_US-lessac-medium uv run pytest tests/speech
REAL_VOICE = os.environ.get("KIT_TEST_VOICE", "")


@pytest.mark.skipif(not REAL_VOICE, reason="set KIT_TEST_VOICE")
def test_real_voice_speaks_a_short_answer() -> None:
    model_dir = Path(os.environ.get("KIT_MODEL_DIR", "data/models"))
    speaker = Speaker(PiperVoiceModel(VoiceConfig(voice=REAL_VOICE, model_dir=model_dir)))

    wav = speaker.speak("Use a 220 Ω resistor in series with the LED.")

    with wave.open(io.BytesIO(wav)) as reader:
        seconds = reader.getnframes() / reader.getframerate()
    assert 1.5 < seconds < 8
