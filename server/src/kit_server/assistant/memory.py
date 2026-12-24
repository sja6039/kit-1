"""What Kit remembers between questions in one app session, for follow-ups (PRD F-6, M4-03).

Text only, and only in the server's memory: each answered question, Kit's answer, and the
boxes it drew (labels and where, in the pixels of the image Claude saw). Never the camera
frame (CLAUDE.md rule 2). The app makes a new session ID each time it starts, so restarting
the app starts fresh; restarting the server forgets everything. Deleting all history forgets
it too.

See "Decision: follow-ups resend earlier turns as text" in docs/kit-1-design.md.
"""

import threading
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime

from kit_server.api.history import HistoryReader
from kit_server.storage.history import HistoryEntry

# How many earlier questions a follow-up sees. Six covers a conversation about one part of
# the circuit; more costs tokens on every question for little gain.
TURNS_REMEMBERED = 6
# Sessions kept at once. One app normally has one; a few more cover restarts of the app while
# the server runs. The least recently used is forgotten first.
SESSIONS_REMEMBERED = 8


@dataclass(frozen=True)
class EarlierBox:
    """A box Kit drew, in the pixels of the image Claude saw then."""

    label: str
    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True)
class EarlierTurn:
    asked_at: datetime
    question: str
    answer: str
    boxes: tuple[EarlierBox, ...] = ()
    # The size of the image Claude saw, so its boxes can be put on the next image.
    image_size: tuple[int, int] | None = None


class SessionMemory:
    def __init__(self) -> None:
        self._sessions: OrderedDict[str, deque[EarlierTurn]] = OrderedDict()
        # The history API clears this from a worker thread.
        self._lock = threading.Lock()

    def recent(self, session_id: str) -> tuple[EarlierTurn, ...]:
        """The session's earlier turns, oldest first."""
        with self._lock:
            turns = self._sessions.get(session_id)
            if turns is None:
                return ()
            self._sessions.move_to_end(session_id)
            return tuple(turns)

    def add(self, session_id: str, turn: EarlierTurn) -> None:
        with self._lock:
            turns = self._sessions.get(session_id)
            if turns is None:
                turns = self._sessions[session_id] = deque(maxlen=TURNS_REMEMBERED)
            self._sessions.move_to_end(session_id)
            turns.append(turn)
            while len(self._sessions) > SESSIONS_REMEMBERED:
                self._sessions.popitem(last=False)

    def forget_all(self) -> None:
        with self._lock:
            self._sessions.clear()


class ForgettingHistory:
    """History whose "delete all" also forgets the session memory: deleting history means
    Kit's follow-ups can't still quote what was deleted."""

    def __init__(self, history: HistoryReader, memory: SessionMemory) -> None:
        self._history = history
        self._memory = memory

    def list(
        self, *, query: str | None = None, limit: int = 50, before: int | None = None
    ) -> list[HistoryEntry]:
        return self._history.list(query=query, limit=limit, before=before)

    def delete_all(self) -> int:
        self._memory.forget_all()
        return self._history.delete_all()
