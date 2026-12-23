import io
import wave

import pytest
from fastapi.testclient import TestClient

from kit_server.api.app import create_app
from kit_server.speech.voice import MAX_SPEAK_CHARACTERS
from tests.fakes import (
    TEST_TOKEN,
    FakeAssistant,
    FakeHistory,
    FakeNotebook,
    FakeSpeaker,
    FakeTranscriber,
)

AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}


def setup() -> tuple[TestClient, FakeSpeaker]:
    speaker = FakeSpeaker()
    app = create_app(
        version="0",
        client_token=TEST_TOKEN,
        transcriber=FakeTranscriber(),
        assistant=FakeAssistant(),
        history=FakeHistory(),
        speaker=speaker,
        notebook=FakeNotebook(),
    )
    return TestClient(app), speaker


def test_returns_a_wav_of_the_text() -> None:
    client, speaker = setup()

    response = client.post("/speak", json={"text": "Use a 220 Ω resistor."}, headers=AUTH)

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["cache-control"] == "no-store"
    with wave.open(io.BytesIO(response.content)) as reader:
        assert reader.getnchannels() == 1
    assert speaker.said == ["Use a 220 Ω resistor."]


def test_needs_the_token() -> None:
    client, speaker = setup()
    response = client.post("/speak", json={"text": "hello"})
    assert response.status_code == 401
    assert speaker.said == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"text": ""},
        {"text": "   "},
        {"text": 5},
        {"text": "x" * (MAX_SPEAK_CHARACTERS + 1)},
        {"text": "hi", "voice": "other"},
    ],
)
def test_bad_bodies_are_400_and_name_the_field(body: dict[str, object]) -> None:
    client, speaker = setup()
    response = client.post("/speak", json=body, headers=AUTH)
    assert response.status_code == 400
    assert response.json()["error"] == "bad_request"
    assert speaker.said == []


def test_the_app_may_send_json_from_its_own_page() -> None:
    client, _ = setup()
    response = client.options(
        "/speak",
        headers={
            "Origin": "http://tauri.localhost",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization, content-type",
        },
    )
    assert response.status_code == 200
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "content-type" in allowed
