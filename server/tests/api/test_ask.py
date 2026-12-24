"""POST /ask against the contract in docs/calling-kit.md, with fake speech and assistant."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from kit_server.answers import (
    Answered,
    Box,
    HighlightAction,
    NotAnswered,
    Reason,
)
from kit_server.api.app import create_app
from kit_server.api.ask import MAX_BODY_BYTES
from kit_server.api.uploads import MAX_IMAGE_BYTES
from tests.fakes import (
    TEST_TOKEN,
    TINY_JPEG,
    FakeAssistant,
    FakeHistory,
    FakeNotebook,
    FakeSpeaker,
    FakeTranscriber,
    make_wav,
)

AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}


def make_client(
    transcriber: FakeTranscriber | None = None, assistant: FakeAssistant | None = None
) -> TestClient:
    app = create_app(
        version="0.0.0",
        client_token=TEST_TOKEN,
        transcriber=transcriber or FakeTranscriber(),
        assistant=assistant or FakeAssistant(),
        history=FakeHistory(),
        speaker=FakeSpeaker(),
        notebook=FakeNotebook(),
    )
    # raise_server_exceptions=False so a crash comes back as the 500 the app would see.
    return TestClient(app, raise_server_exceptions=False)


def post(
    client: TestClient,
    *,
    audio: bytes | None = None,
    image: bytes | None = None,
    data: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    files: dict[str, tuple[str, bytes, str]] = {}
    if audio is not None:
        files["audio"] = ("question.wav", audio, "audio/wav")
    if image is not None:
        files["image"] = ("snapshot.jpg", image, "image/jpeg")
    return client.post(
        "/ask",
        files=files or None,
        data=data if data is not None else {"session_id": "s-1"},
        headers=AUTH if headers is None else headers,
    )


# --- Auth -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer wrong-token"},
        {"Authorization": f"Basic {TEST_TOKEN}"},
        {"Authorization": TEST_TOKEN},
    ],
)
def test_missing_or_wrong_token_is_401_before_anything_is_read(headers: dict[str, str]) -> None:
    transcriber = FakeTranscriber()

    response = post(make_client(transcriber), audio=make_wav(), headers=headers)

    assert response.status_code == 401
    assert response.json()["error"] == "unauthorized"
    assert response.headers["www-authenticate"] == "Bearer"
    assert transcriber.calls == 0


def test_token_scheme_is_case_insensitive() -> None:
    response = post(
        make_client(), audio=make_wav(), headers={"Authorization": f"bearer {TEST_TOKEN}"}
    )

    assert response.status_code == 200


# --- Answered ---------------------------------------------------------------------------------


def test_answer_passes_through_with_its_actions() -> None:
    answer = Answered(
        transcript="which one is the 10k?",
        text="Top left.",
        actions=[HighlightAction(boxes=[Box(label="10 kΩ", x=412, y=188, w=96, h=40)])],
        cost_usd=0.043,
    )

    response = post(make_client(assistant=FakeAssistant(answer)), audio=make_wav())

    assert response.status_code == 200
    assert response.json() == {
        "answered": True,
        "transcript": "which one is the 10k?",
        "text": "Top left.",
        "actions": [
            {
                "type": "highlight",
                "boxes": [{"label": "10 kΩ", "x": 412, "y": 188, "w": 96, "h": 40}],
            }
        ],
        "sources": [],
        "cost_usd": 0.043,
    }


def test_the_assistant_gets_the_checked_question() -> None:
    assistant = FakeAssistant()
    timers = [{"id": "t1", "label": "check the glue", "fire_at": "2026-12-16T18:10:00Z"}]

    post(
        make_client(FakeTranscriber("  what is this?  "), assistant),
        audio=make_wav(),
        image=TINY_JPEG,
        data={"session_id": "abc_123-x", "timers": json.dumps(timers)},
    )

    (question,) = assistant.questions
    assert question.transcript == "what is this?"
    assert question.session_id == "abc_123-x"
    assert question.image == TINY_JPEG
    assert question.image_kind == "image/jpeg"
    assert [t.id for t in question.timers] == ["t1"]


def test_image_and_timers_are_optional() -> None:
    assistant = FakeAssistant()

    response = post(make_client(assistant=assistant), audio=make_wav())

    assert response.status_code == 200
    assert assistant.questions[0].image is None
    assert assistant.questions[0].timers == []


@pytest.mark.parametrize("effort", ["low", "medium", "high"])
def test_the_app_can_choose_the_effort(effort: str) -> None:
    assistant = FakeAssistant()

    response = post(
        make_client(assistant=assistant),
        audio=make_wav(),
        data={"session_id": "s-1", "effort": effort},
    )

    assert response.status_code == 200
    assert assistant.questions[0].effort == effort


def test_without_an_effort_the_server_setting_applies() -> None:
    assistant = FakeAssistant()

    post(make_client(assistant=assistant), audio=make_wav())

    assert assistant.questions[0].effort is None


@pytest.mark.parametrize("effort", ["max", "xhigh", "LOW", "fast"])
def test_costly_or_unknown_efforts_are_refused(effort: str) -> None:
    assistant = FakeAssistant()

    response = post(
        make_client(assistant=assistant),
        audio=make_wav(),
        data={"session_id": "s-1", "effort": effort},
    )

    assert response.status_code == 400
    assert response.json()["field"] == "effort"
    assert assistant.questions == []


# --- Not answered (200 with a reason) ---------------------------------------------------------


def not_answered(response: Any, reason: Reason) -> None:
    assert response.status_code == 200
    body = response.json()
    assert body["answered"] is False
    assert body["reason"] == reason
    assert body["message"]


@pytest.mark.parametrize("spoken", ["", "   \n"])
def test_silence_is_no_speech_and_skips_the_assistant(spoken: str) -> None:
    assistant = FakeAssistant()

    response = post(make_client(FakeTranscriber(spoken), assistant), audio=make_wav())

    not_answered(response, Reason.NO_SPEECH)
    assert assistant.questions == []


def test_undecodable_audio_is_audio_unreadable() -> None:
    transcriber = FakeTranscriber()

    response = post(make_client(transcriber), audio=b"definitely not a wav")

    not_answered(response, Reason.AUDIO_UNREADABLE)
    assert transcriber.calls == 0


def test_image_that_isnt_jpeg_or_png_is_image_unreadable() -> None:
    transcriber = FakeTranscriber()

    response = post(make_client(transcriber), audio=make_wav(), image=b"GIF89a....")

    not_answered(response, Reason.IMAGE_UNREADABLE)
    assert transcriber.calls == 0


def test_assistant_reasons_pass_through() -> None:
    refusal = NotAnswered(reason=Reason.BUDGET_REACHED, message="This month's budget is used up.")

    response = post(make_client(assistant=FakeAssistant(refusal)), audio=make_wav())

    not_answered(response, Reason.BUDGET_REACHED)


# --- 400 and 413 ------------------------------------------------------------------------------


def rejected(response: Any, status: int, field: str) -> None:
    assert response.status_code == status
    body = response.json()
    assert body["error"] == ("too_large" if status == 413 else "bad_request")
    assert body["field"] == field
    assert body["message"]


def test_missing_audio_is_400() -> None:
    rejected(post(make_client(), image=TINY_JPEG), 400, "audio")


@pytest.mark.parametrize("session_id", [None, "", "has space", "../etc", "x" * 101])
def test_bad_session_id_is_400(session_id: str | None) -> None:
    data = {} if session_id is None else {"session_id": session_id}

    rejected(post(make_client(), audio=make_wav(), data=data), 400, "session_id")


@pytest.mark.parametrize(
    "timers",
    [
        "not json",
        '{"id": "t1"}',
        '[{"id": "t1", "label": "x"}]',
        '[{"id": "t1", "label": "x", "fire_at": "2026-12-16T18:10:00"}]',  # no time zone
        json.dumps(
            [{"id": f"t{i}", "label": "x", "fire_at": "2026-12-16T18:10:00Z"} for i in range(51)]
        ),
    ],
)
def test_bad_timers_are_400(timers: str) -> None:
    response = post(make_client(), audio=make_wav(), data={"session_id": "s-1", "timers": timers})

    rejected(response, 400, "timers")


def test_wrong_audio_format_is_400_and_says_what_it_got() -> None:
    response = post(make_client(), audio=make_wav(rate=44_100))

    rejected(response, 400, "audio")
    assert "44100 Hz" in response.json()["message"]


def test_audio_over_60_seconds_is_413() -> None:
    rejected(post(make_client(), audio=make_wav(61)), 413, "audio")


def test_image_over_10_mb_is_413() -> None:
    too_big = TINY_JPEG + b"\x00" * MAX_IMAGE_BYTES

    rejected(post(make_client(), audio=make_wav(), image=too_big), 413, "image")


# --- 500 --------------------------------------------------------------------------------------


class CrashingAssistant(FakeAssistant):
    async def ask(self, question: Any) -> Answered | NotAnswered:
        raise RuntimeError("secret transcript text")


def test_a_crash_is_500_with_an_error_id_and_no_request_content() -> None:
    response = post(make_client(assistant=CrashingAssistant()), audio=make_wav())

    assert response.status_code == 500
    body = response.json()
    assert body["error"] == "server_error"
    assert body["error_id"] in body["message"]
    assert "secret" not in response.text


# --- Auth before the body, and nothing on disk ------------------------------------------------


def test_without_a_token_the_body_is_never_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    from kit_server.api import ask

    parsed: list[bool] = []
    original = ask._InMemoryMultiPartParser.parse  # pyright: ignore[reportPrivateUsage]

    async def spy(self: ask.MultiPartParser) -> Any:
        parsed.append(True)
        return await original(self)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(ask._InMemoryMultiPartParser, "parse", spy)  # pyright: ignore[reportPrivateUsage]

    response = post(make_client(), audio=make_wav(), headers={})

    assert response.status_code == 401
    assert parsed == []


def test_large_uploads_stay_in_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    # Starlette spills uploads over 1 MB to a temp file; audio and images must never touch disk.
    import tempfile

    def no_disk(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("an upload was written to a temporary file")

    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", no_disk)
    big_image = TINY_JPEG + b"\x00" * (MAX_IMAGE_BYTES - len(TINY_JPEG))

    response = post(make_client(), audio=make_wav(60), image=big_image)

    assert response.status_code == 200


def test_declared_oversize_body_is_413_without_reading_it() -> None:
    response = make_client().post(
        "/ask",
        content=b"x",
        headers={
            **AUTH,
            "content-type": "multipart/form-data; boundary=x",
            "content-length": str(MAX_BODY_BYTES + 1),
        },
    )

    rejected(response, 413, "request")


def test_body_that_isnt_a_form_is_400() -> None:
    response = make_client().post("/ask", json={"session_id": "s-1"}, headers=AUTH)

    rejected(response, 400, "request")


def test_audio_sent_as_text_is_400() -> None:
    response = make_client().post(
        "/ask",
        files={"x": ("x", b"", "text/plain")},
        data={"session_id": "s-1", "audio": "hi"},
        headers=AUTH,
    )

    rejected(response, 400, "audio")
