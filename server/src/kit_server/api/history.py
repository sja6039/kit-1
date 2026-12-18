"""GET /history and DELETE /history (docs/calling-kit.md#history)."""

from typing import Annotated, Protocol

from fastapi import APIRouter, Query, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from kit_server.storage.history import MAX_PAGE, HistoryEntry


class HistoryReader(Protocol):
    def list(
        self, *, query: str | None = None, limit: int = 50, before: int | None = None
    ) -> list[HistoryEntry]: ...

    def delete_all(self) -> int: ...


class HistoryItem(BaseModel):
    id: int
    asked_at: str
    transcript: str
    text: str


class HistoryPage(BaseModel):
    items: list[HistoryItem]
    # Pass as `before` to get the next page; null when there's no more.
    next_before: int | None


def history_router(history: HistoryReader) -> APIRouter:
    router = APIRouter()

    @router.get("/history")
    async def list_history(  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        q: Annotated[str | None, Query(max_length=200)] = None,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 50,
        before: Annotated[int | None, Query(ge=1)] = None,
    ) -> HistoryPage:
        query = q.strip() if q else None
        entries = await run_in_threadpool(
            lambda: history.list(query=query or None, limit=limit + 1, before=before)
        )
        page = entries[:limit]
        more = len(entries) > limit
        return HistoryPage(
            items=[HistoryItem(**vars(e)) for e in page],
            next_before=page[-1].id if more and page else None,
        )

    @router.delete("/history", status_code=204)
    async def delete_history() -> Response:  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        await run_in_threadpool(history.delete_all)
        return Response(status_code=204)

    return router
