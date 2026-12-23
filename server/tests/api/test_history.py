from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kit_server.api.app import create_app
from kit_server.storage.history import HistoryStore
from tests.fakes import TEST_TOKEN, FakeAssistant, FakeNotebook, FakeSpeaker, FakeTranscriber

AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}


def setup(tmp_path: Path, count: int = 0) -> tuple[TestClient, HistoryStore]:
    history = HistoryStore(tmp_path / "kit.db", clock=lambda: datetime(2026, 12, 16, tzinfo=UTC))
    for n in range(count):
        history.add(session_id="s", transcript=f"question {n}", text=f"answer {n}", cost_usd=0)
    app = create_app(
        version="0",
        client_token=TEST_TOKEN,
        transcriber=FakeTranscriber(),
        assistant=FakeAssistant(),
        history=history,
        speaker=FakeSpeaker(),
        notebook=FakeNotebook(),
    )
    return TestClient(app), history


@pytest.mark.parametrize("method", ["GET", "DELETE"])
def test_needs_the_token(tmp_path: Path, method: str) -> None:
    client, history = setup(tmp_path, count=1)

    response = client.request(method, "/history")

    assert response.status_code == 401
    assert len(history.list()) == 1


def test_lists_newest_first(tmp_path: Path) -> None:
    client, _ = setup(tmp_path, count=2)

    body = client.get("/history", headers=AUTH).json()

    assert body["next_before"] is None
    assert [i["transcript"] for i in body["items"]] == ["question 1", "question 0"]
    assert set(body["items"][0]) == {"id", "asked_at", "transcript", "text"}
    assert body["items"][0]["asked_at"] == "2026-12-16T00:00:00Z"


def test_searches_with_q(tmp_path: Path) -> None:
    client, _ = setup(tmp_path, count=3)

    body = client.get("/history", params={"q": "answer 1"}, headers=AUTH).json()

    assert [i["text"] for i in body["items"]] == ["answer 1"]


def test_blank_q_lists_everything(tmp_path: Path) -> None:
    client, _ = setup(tmp_path, count=2)

    assert len(client.get("/history", params={"q": "  "}, headers=AUTH).json()["items"]) == 2


def test_pages_until_next_before_is_null(tmp_path: Path) -> None:
    client, _ = setup(tmp_path, count=5)

    seen: list[str] = []
    before: int | None = None
    while True:
        params = {"limit": 2} | ({"before": before} if before else {})
        body = client.get("/history", params=params, headers=AUTH).json()
        seen += [i["transcript"] for i in body["items"]]
        before = body["next_before"]
        if before is None:
            break

    assert seen == [f"question {n}" for n in (4, 3, 2, 1, 0)]


def test_a_full_last_page_says_there_is_no_more(tmp_path: Path) -> None:
    client, _ = setup(tmp_path, count=2)

    assert client.get("/history", params={"limit": 2}, headers=AUTH).json()["next_before"] is None


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"before": 0}, {"q": "x" * 201}])
def test_bad_parameters_are_400(tmp_path: Path, params: dict[str, str | int]) -> None:
    client, _ = setup(tmp_path)

    response = client.get("/history", params=params, headers=AUTH)

    assert response.status_code == 400
    assert response.json()["error"] == "bad_request"


def test_delete_removes_everything(tmp_path: Path) -> None:
    client, history = setup(tmp_path, count=3)

    response = client.delete("/history", headers=AUTH)

    assert response.status_code == 204
    assert history.list() == []
