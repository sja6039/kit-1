"""WebSocket /track: keeps Kit's boxes on their parts in the live video.

The protocol is in docs/calling-kit.md#tracking-boxes-on-live-video-track. In short: one JSON
message with the token and the boxes, then JPEG frames, each answered with where the boxes are
now. Frames are decoded, tracked and dropped; none are kept (CLAUDE.md rule 2).
"""

import asyncio
import io
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Literal, Self, TypedDict

import cv2
import numpy as np
from fastapi import APIRouter, WebSocket
from fastapi.concurrency import run_in_threadpool
from PIL import Image as PILImage
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.types import Message
from starlette.websockets import WebSocketDisconnect

from kit_server.api.auth import token_matches
from kit_server.vision.track import MIN_SIDE, Box, BoxState, Image, PartTracker

logger = logging.getLogger(__name__)

MAX_BOXES = 4  # the most one highlight answer can draw
MAX_FRAME = (1280, 720)
MAX_FRAME_BYTES = 2_000_000  # a 1280x720 JPEG is usually 100 to 300 kB
START_TIMEOUT_S = 10.0  # the boxes message must come this soon after connecting

# OpenCV lets go of Python's lock while it tracks, so boxes update in parallel: four boxes on
# a 1280x720 frame took 53 ms instead of 73 ms on the 2-CPU dev container. Shared by every
# connection.
_box_threads = ThreadPoolExecutor(max_workers=MAX_BOXES, thread_name_prefix="track")

type TrackErrorCode = Literal["unauthorized", "bad_request", "too_large", "image_unreadable"]

# WebSocket close codes (RFC 6455, section 7.4.1).
CLOSE_POLICY = 1008
CLOSE_INVALID = 1007
CLOSE_TOO_BIG = 1009


class TrackBox(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=20)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=MIN_SIDE)
    h: int = Field(ge=MIN_SIDE)


class BoxesMessage(BaseModel):
    """The boxes to follow, on frames of `frame_size`. The first one also carries the token."""

    model_config = ConfigDict(extra="forbid")

    token: str | None = Field(default=None, max_length=200)
    boxes: list[TrackBox] = Field(min_length=1, max_length=MAX_BOXES)
    frame_size: tuple[int, int]

    @model_validator(mode="after")
    def _check(self) -> Self:
        width, height = self.frame_size
        if not (MIN_SIDE <= width <= MAX_FRAME[0] and MIN_SIDE <= height <= MAX_FRAME[1]):
            raise ValueError(f"frame_size must be at most {MAX_FRAME[0]}x{MAX_FRAME[1]}")
        if len({box.id for box in self.boxes}) != len(self.boxes):
            raise ValueError("box ids must be different")
        for box in self.boxes:
            if box.x + box.w > width or box.y + box.h > height:
                raise ValueError(f"box {box.id} goes outside frame_size")
        return self


class TrackedBox(TypedDict):
    id: str
    x: int
    y: int
    w: int
    h: int
    state: BoxState


class TrackReply(TypedDict):
    boxes: list[TrackedBox]


class TrackError(Exception):
    """Ends the connection: the app gets `{"error", "message"}`, then the socket closes."""

    def __init__(self, error: TrackErrorCode, message: str, close_code: int) -> None:
        super().__init__(message)
        self.error = error
        self.message = message
        self.close_code = close_code


def parse_boxes(text: str) -> BoxesMessage:
    try:
        return BoxesMessage.model_validate_json(text)
    except ValidationError as error:
        # Say what's wrong without echoing the input: the message may hold the token.
        first = error.errors(include_input=False)[0]
        where = ".".join(str(part) for part in first["loc"]) or "message"
        raise TrackError("bad_request", f"{where}: {first['msg']}", CLOSE_INVALID) from None


def decode_frame(data: bytes, size: tuple[int, int]) -> Image:
    """A JPEG frame as a BGR image, checked to be `size` before it is decoded."""
    if len(data) > MAX_FRAME_BYTES:
        raise TrackError(
            "too_large", f"Frames must be under {MAX_FRAME_BYTES} bytes.", CLOSE_TOO_BIG
        )
    if not data.startswith(b"\xff\xd8\xff"):
        raise TrackError("image_unreadable", "Frames must be JPEG.", CLOSE_INVALID)
    try:
        # Reads only the header, so a frame of the wrong size is refused before it is decoded.
        with PILImage.open(io.BytesIO(data)) as header:
            got = header.size
    except (OSError, PILImage.DecompressionBombError):
        raise TrackError("image_unreadable", "The frame couldn't be read.", CLOSE_INVALID) from None
    if got != size:
        message = f"The frame is {got[0]}x{got[1]}; frame_size said {size[0]}x{size[1]}."
        raise TrackError("bad_request", message, CLOSE_INVALID)
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:  # pyright: ignore[reportUnnecessaryComparison]  # None when undecodable
        raise TrackError("image_unreadable", "The frame couldn't be decoded.", CLOSE_INVALID)
    return np.asarray(frame, dtype=np.uint8)


class Tracking:
    """One connection's boxes. New boxes start on the next frame, the one they were drawn on."""

    def __init__(self, boxes: BoxesMessage) -> None:
        self._size = boxes.frame_size
        self._waiting: list[TrackBox] | None = boxes.boxes
        self._trackers: dict[str, PartTracker] = {}

    def replace(self, boxes: BoxesMessage) -> None:
        self._size = boxes.frame_size
        self._waiting = boxes.boxes
        self._trackers = {}

    def frame(self, data: bytes) -> TrackReply:
        """Where every box is in this frame. Blocking: decoding and tracking take CPU."""
        frame = decode_frame(data, self._size)
        if self._waiting is not None:
            self._trackers = {
                box.id: PartTracker(frame, Box(box.x, box.y, box.w, box.h)) for box in self._waiting
            }
            self._waiting = None
        else:
            updates = [_box_threads.submit(t.update, frame) for t in self._trackers.values()]
            for update in updates:
                update.result()  # waits, and re-raises anything that went wrong
        return {
            "boxes": [
                {
                    "id": box_id,
                    "x": tracker.box.x,
                    "y": tracker.box.y,
                    "w": tracker.box.w,
                    "h": tracker.box.h,
                    "state": tracker.state,
                }
                for box_id, tracker in self._trackers.items()
            ]
        }


def track_router(client_token: str) -> APIRouter:
    router = APIRouter()

    @router.websocket("/track")
    async def track(websocket: WebSocket) -> None:  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        await websocket.accept()
        try:
            await _serve(websocket, client_token)
        except TrackError as error:
            await websocket.send_json({"error": error.error, "message": error.message})
            await websocket.close(error.close_code)
        except WebSocketDisconnect:
            pass

    return router


async def _serve(websocket: WebSocket, client_token: str) -> None:
    try:
        first = await asyncio.wait_for(websocket.receive(), START_TIMEOUT_S)
    except TimeoutError:
        raise TrackError(
            "bad_request", "Send the boxes message first, within 10 seconds.", CLOSE_POLICY
        ) from None
    text = _text(first)
    if text is None:
        raise TrackError(
            "bad_request", "The first message must be the boxes, as JSON.", CLOSE_POLICY
        )
    start = parse_boxes(text)
    # The browser WebSocket API can't send an Authorization header, so the token comes here.
    if start.token is None or not token_matches(start.token, client_token):
        raise TrackError(
            "unauthorized",
            "Missing or wrong token. Send the server's KIT_CLIENT_TOKEN as `token` in the "
            "first message.",
            CLOSE_POLICY,
        )
    tracking = Tracking(start)
    logger.info("tracking %d boxes", len(start.boxes))
    while True:
        message = await websocket.receive()
        text = _text(message)
        if text is not None:
            tracking.replace(parse_boxes(text))
            continue
        data = message.get("bytes")
        if not isinstance(data, bytes):
            continue
        reply = await run_in_threadpool(tracking.frame, data)
        await websocket.send_json(reply)


def _text(message: Message) -> str | None:
    """A message's text, None for a binary one; raises when the app has disconnected."""
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(message.get("code", 1000))
    text = message.get("text")
    return text if isinstance(text, str) else None
