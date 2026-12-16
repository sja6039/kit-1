"""Builds the HTTP app. Routes are added here as their tickets land (see docs/build-plan.md)."""

from typing import Literal, TypedDict

from fastapi import Depends, FastAPI

from kit_server.api.ask import Assistant, Transcriber, ask_router
from kit_server.api.auth import require_token
from kit_server.api.errors import install_error_handlers


class Health(TypedDict):
    status: Literal["ok"]
    version: str


def create_app(
    *, version: str, client_token: str, transcriber: Transcriber, assistant: Assistant
) -> FastAPI:
    """Create the Kit HTTP app. `version` is reported by /health so deploys can be checked."""
    app = FastAPI(title="KIT-1 server", version=version)
    install_error_handlers(app)

    @app.get("/health")
    def health() -> Health:  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        # No auth on purpose: it reveals nothing but the version, and lets Docker and the
        # desktop app check the server is up before sending a question.
        return {"status": "ok", "version": version}

    # The token check runs before the body is read (see api/ask.py), so a caller without the
    # token can't make Kit read, parse or decode anything.
    app.include_router(
        ask_router(transcriber, assistant), dependencies=[Depends(require_token(client_token))]
    )
    return app
