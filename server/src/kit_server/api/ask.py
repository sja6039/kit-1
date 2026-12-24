"""POST /ask: check the request, transcribe the question, hand it to the assistant.

The contract (fields, limits, reason codes, errors) is docs/calling-kit.md; keep them in step.
Speech and the assistant come in as interfaces, so this module holds no Whisper or Claude code
and its tests run with fakes.
"""

import json
import logging
import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Protocol

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import TypeAdapter, ValidationError
from starlette.datastructures import FormData, UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from kit_server.answers import Answered, NotAnswered, Reason, RunningTimer
from kit_server.api.errors import RequestRejectedError
from kit_server.api.uploads import (
    MAX_AUDIO_BYTES,
    MAX_IMAGE_BYTES,
    AudioFormatError,
    AudioTooLongError,
    AudioUnreadableError,
    ImageKind,
    check_wav,
    image_kind,
)

logger = logging.getLogger(__name__)

# Letters, digits, - and _: safe to log and to use as a key later (follow-ups, M4-03).
_SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")

_TIMERS = TypeAdapter(list[RunningTimer])

# A question can't involve more timers than this; more means the app is misbehaving.
MAX_TIMERS = 50
# Efforts the app may ask for (M4-04 settings). xhigh and max cost far more per question, so
# only the server's .env can choose them.
ASK_EFFORTS = ("low", "medium", "high")

# Text fields (session_id, timers) are small; 64 KB is far more than 50 timers need.
MAX_TEXT_FIELD_BYTES = 64 * 1024

# The whole request: the largest audio and image plus the text fields and multipart overhead.
MAX_BODY_BYTES = MAX_AUDIO_BYTES + MAX_IMAGE_BYTES + 2 * MAX_TEXT_FIELD_BYTES


class _InMemoryMultiPartParser(MultiPartParser):
    # Starlette writes uploads over 1 MB to a temporary file. Audio and camera frames must never
    # touch disk (CLAUDE.md rule 2), so keep everything up to the body limit in memory.
    spool_max_size = MAX_BODY_BYTES


@dataclass(frozen=True)
class Question:
    """A checked question, ready for the assistant."""

    transcript: str
    session_id: str
    image: bytes | None
    image_kind: ImageKind | None
    timers: list[RunningTimer]
    # From Sam's settings; None means the server's KIT_CLAUDE_EFFORT.
    effort: str | None = None


class Transcriber(Protocol):
    def transcribe(self, wav: bytes) -> str:
        """Text spoken in a checked 16 kHz mono WAV; empty or blank when nothing was said."""
        ...


class Assistant(Protocol):
    async def ask(self, question: Question) -> Answered | NotAnswered: ...


def ask_router(transcriber: Transcriber, assistant: Assistant) -> APIRouter:
    router = APIRouter()

    @router.post("/ask")
    async def ask(  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        request: Request,
    ) -> Answered | NotAnswered:
        # The route takes the raw request rather than form parameters on purpose: FastAPI parses
        # form parameters before running dependencies, which would let a caller without the
        # token make Kit read and parse uploads. Here the token check (a router dependency) runs
        # first, then the body is read into memory with a hard size cap.
        form = await _read_form(request)
        try:
            return await _answer(form, transcriber, assistant)
        finally:
            await form.close()  # frees the in-memory audio and image

    return router


async def _answer(
    form: FormData, transcriber: Transcriber, assistant: Assistant
) -> Answered | NotAnswered:
    # Every 400 and 413 is decided before any decoding, so a bad request costs nothing.
    session = _check_session_id(_text_field(form, "session_id"))
    running_timers = _parse_timers(_text_field(form, "timers"))
    effort = _check_effort(_text_field(form, "effort"))
    audio_bytes = await _read_required(_file_field(form, "audio"), "audio", MAX_AUDIO_BYTES)
    image_bytes = await _read_optional(_file_field(form, "image"), "image", MAX_IMAGE_BYTES)

    try:
        check_wav(audio_bytes)
    except AudioUnreadableError:
        return _not_answered(
            Reason.AUDIO_UNREADABLE,
            "I couldn't play that recording. Try again; if it keeps happening, the app "
            "is sending audio in the wrong format.",
        )
    except AudioFormatError as error:
        raise RequestRejectedError(400, "bad_request", str(error), field="audio") from None
    except AudioTooLongError as error:
        raise RequestRejectedError(413, "too_large", str(error), field="audio") from None

    kind = image_kind(image_bytes) if image_bytes is not None else None
    if image_bytes is not None and kind is None:
        return _not_answered(
            Reason.IMAGE_UNREADABLE,
            "I couldn't read the camera frame. Ask again, or turn the camera off and ask "
            "without it.",
        )

    # Whisper is slow, blocking work; keep it off the event loop.
    transcript = (await run_in_threadpool(transcriber.transcribe, audio_bytes)).strip()
    if not transcript:
        return _not_answered(
            Reason.NO_SPEECH, "I didn't hear anything. Hold the hotkey while you speak."
        )

    result = await assistant.ask(
        Question(
            transcript=transcript,
            session_id=session,
            image=image_bytes,
            image_kind=kind,
            timers=running_timers,
            effort=effort,
        )
    )
    # Counts and codes only: never the transcript, answer or image (CLAUDE.md rule 2).
    logger.info(
        "ask answered=%s reason=%s image=%s timers=%d",
        result.answered,
        getattr(result, "reason", "-"),
        kind or "none",
        len(running_timers),
    )
    return result


async def _read_form(request: Request) -> FormData:
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise RequestRejectedError(
            400, "bad_request", "the request must be multipart/form-data", field="request"
        )
    too_large = RequestRejectedError(
        413,
        "too_large",
        f"the request must be at most {MAX_BODY_BYTES:,} bytes "
        "(audio up to 60 seconds, image up to 10 MB)",
        field="request",
    )
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        raise too_large  # refuse without reading a byte

    # Count as we read: Content-Length can be missing or wrong.
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise too_large

    async def chunks() -> AsyncGenerator[bytes]:
        yield bytes(body)

    parser = _InMemoryMultiPartParser(
        request.headers, chunks(), max_files=2, max_fields=4, max_part_size=MAX_TEXT_FIELD_BYTES
    )
    try:
        return await parser.parse()
    except MultiPartException as error:
        raise RequestRejectedError(400, "bad_request", error.message, field="request") from None


def _text_field(form: FormData, name: str) -> str | None:
    value = form.get(name)
    if value is None or isinstance(value, str):
        return value
    raise RequestRejectedError(400, "bad_request", f"{name} must be text, not a file", field=name)


def _file_field(form: FormData, name: str) -> UploadFile | None:
    value = form.get(name)
    if value is None or isinstance(value, UploadFile):
        return value
    raise RequestRejectedError(400, "bad_request", f"{name} must be a file", field=name)


def _not_answered(reason: Reason, message: str) -> NotAnswered:
    logger.info("ask answered=False reason=%s", reason)
    return NotAnswered(reason=reason, message=message)


def _check_session_id(raw: str | None) -> str:
    if raw is None or not _SESSION_ID.fullmatch(raw):
        raise RequestRejectedError(
            400,
            "bad_request",
            "session_id is required: 1 to 100 letters, digits, - or _",
            field="session_id",
        )
    return raw


def _check_effort(raw: str | None) -> str | None:
    if raw is None or raw == "":
        return None
    if raw not in ASK_EFFORTS:
        raise RequestRejectedError(
            400,
            "bad_request",
            f"effort must be one of {', '.join(ASK_EFFORTS)}",
            field="effort",
        )
    return raw


def _parse_timers(raw: str | None) -> list[RunningTimer]:
    if raw is None or raw == "":
        return []
    try:
        parsed = _TIMERS.validate_python(json.loads(raw))
    except (json.JSONDecodeError, ValidationError):
        raise RequestRejectedError(
            400,
            "bad_request",
            "timers must be a JSON list of {id, label, fire_at} with fire_at as a UTC time "
            'like "2026-12-16T18:10:00Z"',
            field="timers",
        ) from None
    if len(parsed) > MAX_TIMERS:
        raise RequestRejectedError(
            400, "bad_request", f"timers can hold at most {MAX_TIMERS} entries", field="timers"
        )
    return parsed


async def _read_required(upload: UploadFile | None, field: str, limit: int) -> bytes:
    data = await _read_optional(upload, field, limit)
    if data is None:
        raise RequestRejectedError(400, "bad_request", f"{field} is required", field=field)
    return data


async def _read_optional(upload: UploadFile | None, field: str, limit: int) -> bytes | None:
    if upload is None:
        return None
    # Read one byte past the limit: enough to know it's too big without reading it all.
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise RequestRejectedError(
            413, "too_large", f"{field} must be at most {limit:,} bytes", field=field
        )
    return data
