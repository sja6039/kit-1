import pytest
from fastapi.testclient import TestClient

from kit_server.api.app import create_app
from tests.fakes import (
    TEST_TOKEN,
    FakeAssistant,
    FakeHistory,
    FakeNotebook,
    FakeSpeaker,
    FakeTranscriber,
)


def test_health_reports_ok_and_the_version_without_a_token() -> None:
    client = TestClient(
        create_app(
            version="1.2.3",
            client_token=TEST_TOKEN,
            transcriber=FakeTranscriber(),
            assistant=FakeAssistant(),
            history=FakeHistory(),
            speaker=FakeSpeaker(),
            notebook=FakeNotebook(),
        )
    )

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "1.2.3"}


def make_client() -> TestClient:
    return TestClient(
        create_app(
            version="1.2.3",
            client_token=TEST_TOKEN,
            transcriber=FakeTranscriber(),
            assistant=FakeAssistant(),
            history=FakeHistory(),
            speaker=FakeSpeaker(),
            notebook=FakeNotebook(),
        )
    )


@pytest.mark.parametrize("origin", ["http://tauri.localhost", "tauri://localhost"])
def test_the_desktop_app_may_call_with_its_token(origin: str) -> None:
    preflight = make_client().options(
        "/history",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin
    assert "authorization" in preflight.headers["access-control-allow-headers"].lower()


def test_other_web_pages_may_not() -> None:
    response = make_client().get("/health", headers={"Origin": "https://evil.example"})

    assert "access-control-allow-origin" not in response.headers
