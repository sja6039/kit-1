from fastapi.testclient import TestClient

from kit_server.api.app import create_app
from tests.fakes import TEST_TOKEN, FakeAssistant, FakeHistory, FakeTranscriber


def test_health_reports_ok_and_the_version_without_a_token() -> None:
    client = TestClient(
        create_app(
            version="1.2.3",
            client_token=TEST_TOKEN,
            transcriber=FakeTranscriber(),
            assistant=FakeAssistant(),
            history=FakeHistory(),
        )
    )

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "1.2.3"}
