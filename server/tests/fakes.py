"""Fakes and synthetic inputs for tests. No real audio, images or notes (CLAUDE.md rule 2)."""

import io
import wave

from kit_server.answers import Answered, NotAnswered
from kit_server.api.ask import Question
from kit_server.storage.history import HistoryEntry
from kit_server.storage.notebook import Note, Project

# Made-up, long enough to pass the settings check; never used anywhere real.
TEST_TOKEN = "test-token-0123456789-abcdefghijklmnop"  # noqa: S105  # made up

# The smallest valid headers; enough for the signature check (full decoding is M2-01).
TINY_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
TINY_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


class FakeNotebook:
    """An empty notebook, for app tests that don't touch notes."""

    def projects(self) -> list[Project]:
        return []

    def current(self) -> Project | None:
        return None

    def list_notes(self, *, project: str | None = None, query: str | None = None) -> list[Note]:
        return []

    def update_note(self, note_id: int, text: str) -> Note:
        raise KeyError(note_id)

    def delete_note(self, note_id: int) -> None:
        raise KeyError(note_id)


class FakeSpeaker:
    """Says nothing, quickly: a tiny valid WAV, and remembers what it was asked to say."""

    def __init__(self) -> None:
        self.said: list[str] = []

    def speak(self, text: str) -> bytes:
        self.said.append(text)
        return make_wav(seconds=0.1)


def make_wav(
    seconds: float = 1.0, *, rate: int = 16_000, channels: int = 1, sample_width: int = 2
) -> bytes:
    """Silent WAV of the given shape, generated in memory."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(sample_width)
        wav.setframerate(rate)
        wav.writeframes(b"\x00" * int(seconds * rate) * channels * sample_width)
    return buffer.getvalue()


class FakeTranscriber:
    def __init__(self, text: str = "Kit, which one is the 10k resistor?") -> None:
        self.text = text
        self.calls = 0

    def transcribe(self, wav: bytes) -> str:
        self.calls += 1
        return self.text


class FakeAssistant:
    def __init__(self, result: Answered | NotAnswered | None = None) -> None:
        self.result = result or Answered(
            transcript="Kit, which one is the 10k resistor?",
            text="Top left, brown-black-orange.",
            cost_usd=0.01,
        )
        self.questions: list[Question] = []

    async def ask(self, question: Question) -> Answered | NotAnswered:
        self.questions.append(question)
        return self.result


class FakeHistory:
    def __init__(self) -> None:
        self.deleted = 0

    def list(
        self, *, query: str | None = None, limit: int = 50, before: int | None = None
    ) -> list[HistoryEntry]:
        return []

    def delete_all(self) -> int:
        self.deleted += 1
        return 0
