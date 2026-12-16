"""Stand-ins wired into the server until the real parts land. Delete each when its ticket does.

They answer honestly rather than pretending, so `/ask` works end to end before they land.
"""


class PlaceholderTranscriber:
    """Replaced by Whisper in M1-02."""

    def transcribe(self, wav: bytes) -> str:
        # Nothing heard, so /ask answers no_speech and never sends Claude a made-up question
        # (each one costs money). To try Claude before M1-02, use scripts/ask_claude.py.
        return ""
