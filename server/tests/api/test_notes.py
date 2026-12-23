"""/notes and /projects. Every note here is made up (CLAUDE.md rule 2)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kit_server.api.app import create_app
from kit_server.storage.notebook import NotebookStore
from tests.fakes import TEST_TOKEN, FakeAssistant, FakeHistory, FakeSpeaker, FakeTranscriber

AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}


def setup(tmp_path: Path) -> tuple[TestClient, NotebookStore]:
    notebook = NotebookStore(tmp_path / "kit.db")
    app = create_app(
        version="0",
        client_token=TEST_TOKEN,
        transcriber=FakeTranscriber(),
        assistant=FakeAssistant(),
        history=FakeHistory(),
        speaker=FakeSpeaker(),
        notebook=notebook,
    )
    return TestClient(app), notebook


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/notes"), ("GET", "/projects"), ("PATCH", "/notes/1"), ("DELETE", "/notes/1")],
)
def test_needs_the_token(tmp_path: Path, method: str, path: str) -> None:
    client, _ = setup(tmp_path)
    assert client.request(method, path, json={"text": "x"}).status_code == 401


def test_lists_projects_and_notes_newest_first_with_filters(tmp_path: Path) -> None:
    client, notebook = setup(tmp_path)
    notebook.start_project("Clock")
    notebook.add_note("regulator is an LDO")
    notebook.start_project("LED cube")
    notebook.add_note("pin 4 is TX")

    assert client.get("/projects", headers=AUTH).json() == {
        "names": ["Clock", "LED cube"],
        "current": "LED cube",
    }
    notes = client.get("/notes", headers=AUTH).json()
    assert [(n["project"], n["text"]) for n in notes] == [
        ("LED cube", "pin 4 is TX"),
        ("Clock", "regulator is an LDO"),
    ]
    assert set(notes[0]) == {"id", "project", "text", "noted_at"}
    only_clock = client.get("/notes", params={"project": "Clock"}, headers=AUTH).json()
    assert [n["text"] for n in only_clock] == ["regulator is an LDO"]
    searched = client.get("/notes", params={"q": "pin"}, headers=AUTH).json()
    assert [n["text"] for n in searched] == ["pin 4 is TX"]


def test_edits_and_deletes_a_note(tmp_path: Path) -> None:
    client, notebook = setup(tmp_path)
    notebook.start_project("LED cube")
    note = notebook.add_note("pin 4 is RX")

    changed = client.patch(f"/notes/{note.id}", json={"text": "pin 4 is TX"}, headers=AUTH)
    assert changed.status_code == 200
    assert changed.json()["text"] == "pin 4 is TX"

    assert client.delete(f"/notes/{note.id}", headers=AUTH).status_code == 204
    assert client.get("/notes", headers=AUTH).json() == []


def test_a_missing_note_is_404_in_the_usual_shape(tmp_path: Path) -> None:
    client, _ = setup(tmp_path)
    for response in (
        client.patch("/notes/99", json={"text": "x"}, headers=AUTH),
        client.delete("/notes/99", headers=AUTH),
    ):
        assert response.status_code == 404
        assert response.json() == {
            "error": "not_found",
            "field": "id",
            "message": "There's no note 99.",
        }


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": "   "}, {"text": "x", "extra": 1}])
def test_bad_edits_are_400(tmp_path: Path, body: dict[str, object]) -> None:
    client, notebook = setup(tmp_path)
    notebook.start_project("LED cube")
    note = notebook.add_note("pin 4 is TX")
    response = client.patch(f"/notes/{note.id}", json=body, headers=AUTH)
    assert response.status_code == 400
    assert notebook.list_notes()[0].text == "pin 4 is TX"


def test_the_app_may_patch_from_its_own_page(tmp_path: Path) -> None:
    client, _ = setup(tmp_path)
    response = client.options(
        "/notes/1",
        headers={
            "Origin": "http://tauri.localhost",
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "authorization, content-type",
        },
    )
    assert response.status_code == 200
    assert "PATCH" in response.headers["access-control-allow-methods"]
