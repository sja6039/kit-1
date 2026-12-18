"""Error responses: one JSON shape for every 400, 401, 404, 413 and 500
(docs/calling-kit.md#errors).

    {"error": "bad_request", "field": "session_id", "message": "session_id is required: ..."}

`error` is a stable code, `field` names the request field when there is one, and `message` says
what to fix. A 500 carries `error_id` instead, which also appears in the server log.
"""

import logging
import secrets
from collections.abc import Mapping, Sequence
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

ErrorCode = Literal["bad_request", "unauthorized", "not_found", "too_large", "server_error"]


class RequestRejectedError(Exception):
    """A request Kit won't process. Raised anywhere in a route; becomes the JSON error."""

    def __init__(
        self, status: int, error: ErrorCode, message: str, *, field: str | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.error = error
        self.message = message
        self.field = field


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestRejectedError)
    async def rejected(  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        _request: Request, exc: RequestRejectedError
    ) -> JSONResponse:
        body: dict[str, str] = {"error": exc.error, "message": exc.message}
        if exc.field is not None:
            body["field"] = exc.field
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        return JSONResponse(body, status_code=exc.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def invalid(  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # FastAPI's own checks (e.g. a body that isn't a form at all). Same shape as ours, and
        # 400 rather than FastAPI's 422, as the calling doc promises.
        errors: Sequence[Mapping[str, object]] = exc.errors()
        first: Mapping[str, object] = errors[0] if errors else {}
        location = first.get("loc")
        parts: tuple[object, ...] = location if isinstance(location, tuple) else ()  # pyright: ignore[reportUnknownVariableType]  # FastAPI types loc loosely
        field = str(parts[-1]) if parts else "request"
        return JSONResponse(
            {"error": "bad_request", "field": field, "message": str(first.get("msg", "invalid"))},
            status_code=400,
        )

    @app.exception_handler(Exception)
    async def crashed(  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        _request: Request, _exc: Exception
    ) -> JSONResponse:
        # The id ties what the app shows to the traceback in the server log, without putting
        # anything from the request (audio, transcript, image) into the response.
        error_id = secrets.token_hex(4)
        logger.exception("unhandled error, error_id=%s", error_id)
        return JSONResponse(
            {
                "error": "server_error",
                "error_id": error_id,
                "message": f"Kit hit a bug. Find error_id {error_id} in the server log.",
            },
            status_code=500,
        )
