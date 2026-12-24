"""WebSocket /track, end to end with generated frames (tests/vision/scenes.py)."""

import asyncio
import json
import socket
import threading
import time
from typing import Any

import cv2
import pytest
import uvicorn
import websockets
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from kit_server.api.app import create_app
from kit_server.api.track import MAX_FRAME_BYTES
from tests.fakes import (
    TEST_TOKEN,
    FakeAssistant,
    FakeHistory,
    FakeNotebook,
    FakeSpeaker,
    FakeTranscriber,
)
from tests.vision.scenes import CHIP_H, CHIP_W, HEIGHT, WIDTH, Scene, Step, covered, slide


def client() -> TestClient:
    app = create_app(
        version="0",
        client_token=TEST_TOKEN,
        transcriber=FakeTranscriber(),
        assistant=FakeAssistant(),
        history=FakeHistory(),
        speaker=FakeSpeaker(),
        notebook=FakeNotebook(),
    )
    return TestClient(app)


def jpeg(step: Step, scene: Scene) -> bytes:
    ok, data = cv2.imencode(".jpg", scene.frame(step), [cv2.IMWRITE_JPEG_QUALITY, 85])
    assert ok
    return data.tobytes()


def start(x: int, y: int, **changes: Any) -> str:
    message: dict[str, Any] = {
        "token": TEST_TOKEN,
        "boxes": [{"id": "b1", "x": x, "y": y, "w": CHIP_W, "h": CHIP_H}],
        "frame_size": [WIDTH, HEIGHT],
    }
    return json.dumps(message | changes)


def refused(ws: WebSocketTestSession) -> tuple[dict[str, Any], int]:
    """The error the server sent, and the close code it hung up with."""
    error: dict[str, Any] = ws.receive_json()
    with pytest.raises(WebSocketDisconnect) as closed:
        ws.receive_text()
    return error, closed.value.code


def test_boxes_follow_a_sliding_chip() -> None:
    scene, steps = Scene(), slide()
    with client().websocket_connect("/track") as ws:
        ws.send_text(start(steps[0].x, steps[0].y))
        replies: list[dict[str, Any]] = []
        for step in steps[:30]:
            ws.send_bytes(jpeg(step, scene))
            replies.append(ws.receive_json())

    first, last = replies[0]["boxes"][0], replies[-1]["boxes"][0]
    assert first == {"id": "b1", "x": 300, "y": 300, "w": 96, "h": 48, "state": "tracking"}
    assert last["state"] == "tracking"
    assert abs(last["x"] - steps[29].x) <= 6
    assert abs(last["y"] - steps[29].y) <= 6


def test_a_covered_chip_is_reported_lost() -> None:
    scene, steps = Scene(), covered()
    with client().websocket_connect("/track") as ws:
        ws.send_text(start(steps[0].x, steps[0].y))
        states: list[str] = []
        for step in steps:
            ws.send_bytes(jpeg(step, scene))
            states.append(ws.receive_json()["boxes"][0]["state"])

    assert states[15] == "lost"
    assert states[-1] == "tracking"


def test_new_boxes_start_on_the_next_frame() -> None:
    scene = Scene()
    with client().websocket_connect("/track") as ws:
        ws.send_text(start(600, 300))
        ws.send_bytes(jpeg(Step(600, 300), scene))
        ws.receive_json()
        moved = json.dumps(
            {
                "boxes": [{"id": "b2", "x": 300, "y": 200, "w": 96, "h": 48}],
                "frame_size": [1280, 720],
            }
        )
        ws.send_text(moved)
        ws.send_bytes(jpeg(Step(300, 200), scene))
        reply = ws.receive_json()

    assert [box["id"] for box in reply["boxes"]] == ["b2"]
    assert reply["boxes"][0]["x"] == 300


def test_a_wrong_token_is_refused() -> None:
    with client().websocket_connect("/track") as ws:
        ws.send_text(start(600, 300, token="not-the-token"))  # noqa: S106  # made up
        error, code = refused(ws)

    assert error["error"] == "unauthorized"
    assert code == 1008


def test_a_missing_token_is_refused() -> None:
    message = json.loads(start(600, 300))
    del message["token"]
    with client().websocket_connect("/track") as ws:
        ws.send_text(json.dumps(message))
        error, code = refused(ws)

    assert error["error"] == "unauthorized"
    assert code == 1008


def test_a_frame_before_the_boxes_is_refused() -> None:
    with client().websocket_connect("/track") as ws:
        ws.send_bytes(jpeg(Step(600, 300), Scene()))
        error, code = refused(ws)

    assert error["error"] == "bad_request"
    assert code == 1008


@pytest.mark.parametrize(
    ("changes", "says"),
    [
        ({"frame_size": [1920, 1080]}, "at most 1280x720"),
        ({"boxes": []}, "boxes"),
        ({"boxes": [{"id": "b1", "x": 1250, "y": 0, "w": 96, "h": 48}]}, "outside frame_size"),
        (
            {"boxes": [{"id": "a", "x": 0, "y": 0, "w": 9, "h": 9}] * 2},
            "ids must be different",
        ),
        ({"colour": "red"}, "colour"),
    ],
)
def test_bad_boxes_are_refused(changes: dict[str, Any], says: str) -> None:
    with client().websocket_connect("/track") as ws:
        ws.send_text(start(600, 300, **changes))
        error, code = refused(ws)

    assert error["error"] == "bad_request"
    assert says in error["message"]
    assert TEST_TOKEN not in error["message"]
    assert code == 1007


def test_a_frame_of_the_wrong_size_is_refused() -> None:
    small = cv2.imencode(".jpg", Scene().frame(Step(600, 300))[:360, :640])[1].tobytes()
    with client().websocket_connect("/track") as ws:
        ws.send_text(start(600, 300))
        ws.send_bytes(small)
        error, _ = refused(ws)

    assert error["error"] == "bad_request"
    assert "640x360" in error["message"]


@pytest.mark.parametrize(
    ("frame", "reason"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"0" * 100, "image_unreadable"),
        (b"\xff\xd8\xff" + b"0" * 100, "image_unreadable"),
        (b"\xff\xd8\xff" + b"0" * MAX_FRAME_BYTES, "too_large"),
    ],
)
def test_frames_that_arent_jpeg_or_are_too_big_are_refused(frame: bytes, reason: str) -> None:
    with client().websocket_connect("/track") as ws:
        ws.send_text(start(600, 300))
        ws.send_bytes(frame)
        error, _ = refused(ws)

    assert error["error"] == reason


def test_a_real_server_accepts_websockets() -> None:
    """The tests above run in-process; this one goes through uvicorn, as on the Kit container.

    uvicorn needs a WebSocket library installed to serve /track at all (`websockets`).
    """
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(client().app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    scene = Scene()

    async def talk() -> dict[str, Any]:
        async with websockets.connect(f"ws://127.0.0.1:{port}/track") as ws:
            await ws.send(start(600, 300))
            await ws.send(jpeg(Step(600, 300), scene))
            return json.loads(await ws.recv())

    try:
        reply = asyncio.run(talk())
    finally:
        server.should_exit = True
        thread.join(10)

    assert reply["boxes"][0]["state"] == "tracking"
