"""GET /notes, PATCH /notes/{id}, DELETE /notes/{id} and GET /projects (docs/calling-kit.md#notes).

So Sam can list, fix and delete notes in the app (PRD F-10). Note text is never logged.
"""

from typing import Annotated, Protocol

from fastapi import APIRouter, Path, Query, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from kit_server.api.errors import RequestRejectedError
from kit_server.storage.notebook import MAX_NOTE, Note, NotebookError, Project


class Notebook(Protocol):
    def projects(self) -> list[Project]: ...
    def current(self) -> Project | None: ...
    def list_notes(self, *, project: str | None = None, query: str | None = None) -> list[Note]: ...
    def update_note(self, note_id: int, text: str) -> Note: ...
    def delete_note(self, note_id: int) -> None: ...


class NoteItem(BaseModel):
    id: int
    project: str
    text: str
    noted_at: str


class NoteChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_NOTE)


class Projects(BaseModel):
    names: list[str]
    current: str | None


NoteId = Annotated[int, Path(ge=1)]


def _missing(note_id: int) -> RequestRejectedError:
    return RequestRejectedError(404, "not_found", f"There's no note {note_id}.", field="id")


def notes_router(notebook: Notebook) -> APIRouter:
    router = APIRouter()

    @router.get("/projects")
    async def list_projects() -> Projects:  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        def read() -> Projects:
            current = notebook.current()
            return Projects(
                names=[p.name for p in notebook.projects()],
                current=current.name if current else None,
            )

        return await run_in_threadpool(read)

    @router.get("/notes")
    async def list_notes(  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        project: Annotated[str | None, Query(max_length=80)] = None,
        q: Annotated[str | None, Query(max_length=200)] = None,
    ) -> list[NoteItem]:
        notes = await run_in_threadpool(
            lambda: notebook.list_notes(
                project=project.strip() or None if project else None,
                query=q.strip() or None if q else None,
            )
        )
        return [NoteItem(**vars(note)) for note in notes]

    @router.patch("/notes/{note_id}")
    async def change_note(note_id: NoteId, change: NoteChange) -> NoteItem:  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        try:
            note = await run_in_threadpool(notebook.update_note, note_id, change.text)
        except KeyError:
            raise _missing(note_id) from None
        except NotebookError as error:
            raise RequestRejectedError(400, "bad_request", str(error), field="text") from None
        return NoteItem(**vars(note))

    @router.delete("/notes/{note_id}", status_code=204)
    async def delete_note(note_id: NoteId) -> Response:  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        try:
            await run_in_threadpool(notebook.delete_note, note_id)
        except KeyError:
            raise _missing(note_id) from None
        return Response(status_code=204)

    return router
