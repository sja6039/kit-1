from fastapi.testclient import TestClient

from kit_server.api.app import create_app


def test_health_reports_ok_and_the_version() -> None:
    client = TestClient(create_app(version="1.2.3"))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "1.2.3"}
