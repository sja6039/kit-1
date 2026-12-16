"""Stand-ins wired into the server until the real parts land. Delete each when its ticket does.

They answer honestly rather than pretending: `/ask` works end to end and says what's missing.
"""

from kit_server.answers import NotAnswered, Reason
from kit_server.api.ask import Question


class PlaceholderTranscriber:
    """Replaced by Whisper in M1-02."""

    def transcribe(self, wav: bytes) -> str:
        return "(speech recognition arrives with ticket M1-02)"


class PlaceholderAssistant:
    """Replaced by the Claude tool loop in M1-03."""

    async def ask(self, question: Question) -> NotAnswered:
        return NotAnswered(
            reason=Reason.CLAUDE_UNAVAILABLE,
            message="Kit can't think yet: the Claude connection arrives with ticket M1-03.",
        )
