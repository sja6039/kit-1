"""Saves every answered question to history (PRD F-11), around any assistant."""

import logging
from typing import Protocol

from fastapi.concurrency import run_in_threadpool

from kit_server.answers import Answered, NotAnswered
from kit_server.api.ask import Assistant, Question

logger = logging.getLogger(__name__)


class HistoryWriter(Protocol):
    def add(self, *, session_id: str, transcript: str, text: str, cost_usd: float) -> int: ...


class RecordingAssistant:
    def __init__(self, inner: Assistant, history: HistoryWriter) -> None:
        self._inner = inner
        self._history = history

    async def ask(self, question: Question) -> Answered | NotAnswered:
        result = await self._inner.ask(question)
        if isinstance(result, Answered):
            try:
                await run_in_threadpool(
                    lambda: self._history.add(
                        session_id=question.session_id,
                        transcript=result.transcript,
                        text=result.text,
                        cost_usd=result.cost_usd,
                    )
                )
            except Exception:
                # The answer is already paid for; Sam should still get it. The log says why
                # history missed it, without the question or answer.
                logger.exception("couldn't save the answer to history")
        return result
