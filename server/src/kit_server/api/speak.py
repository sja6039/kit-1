"""POST /speak: text in, a WAV of Kit saying it out (docs/calling-kit.md#other-endpoints)."""

from typing import Protocol

from fastapi import APIRouter, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from kit_server.api.errors import RequestRejectedError
from kit_server.speech.voice import MAX_SPEAK_CHARACTERS


class SpeechMaker(Protocol):
    def speak(self, text: str) -> bytes: ...


class SpeakRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_SPEAK_CHARACTERS)


def speak_router(speaker: SpeechMaker) -> APIRouter:
    router = APIRouter()

    @router.post("/speak", response_class=Response)
    async def speak(request: SpeakRequest) -> Response:  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        if not request.text.strip():
            raise RequestRejectedError(400, "bad_request", "text is blank.", field="text")
        # Synthesis is blocking CPU work; keep it off the event loop.
        wav = await run_in_threadpool(speaker.speak, request.text)
        return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    return router
