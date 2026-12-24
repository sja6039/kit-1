"""Builds the HTTP app. Routes are added here as their tickets land (see docs/build-plan.md)."""

from typing import Literal, TypedDict

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from kit_server.api.ask import Assistant, Transcriber, ask_router
from kit_server.api.auth import require_token
from kit_server.api.errors import install_error_handlers
from kit_server.api.history import HistoryReader, history_router
from kit_server.api.notes import Notebook, notes_router
from kit_server.api.speak import SpeechMaker, speak_router
from kit_server.api.track import track_router

# Where the desktop app's pages come from: Tauri on Windows, Tauri elsewhere, and the Vite dev
# server. Browsers send these as `Origin`; only these may call Kit from a web page. The token
# is still required; this only lets the app's own page read the replies.
APP_ORIGINS = ("http://tauri.localhost", "tauri://localhost", "http://localhost:1420")


class Health(TypedDict):
    status: Literal["ok"]
    version: str


def create_app(
    *,
    version: str,
    client_token: str,
    transcriber: Transcriber,
    assistant: Assistant,
    history: HistoryReader,
    speaker: SpeechMaker,
    notebook: Notebook,
) -> FastAPI:
    """Create the Kit HTTP app. `version` is reported by /health so deploys can be checked."""
    app = FastAPI(title="KIT-1 server", version=version)
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(APP_ORIGINS),
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        # Content-Type: /speak takes JSON, which makes the browser ask first (a preflight).
        allow_headers=["Authorization", "Content-Type"],
        max_age=600,
    )

    @app.get("/health")
    def health() -> Health:  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        # No auth on purpose: it reveals nothing but the version, and lets Docker and the
        # desktop app check the server is up before sending a question.
        return {"status": "ok", "version": version}

    # The token check runs before the body is read (see api/ask.py), so a caller without the
    # token can't make Kit read, parse or decode anything.
    authorized = [Depends(require_token(client_token))]
    app.include_router(ask_router(transcriber, assistant), dependencies=authorized)
    app.include_router(history_router(history), dependencies=authorized)
    app.include_router(speak_router(speaker), dependencies=authorized)
    app.include_router(notes_router(notebook), dependencies=authorized)
    # WebSockets can't carry an Authorization header from a browser: /track checks the token
    # sent in its first message instead.
    app.include_router(track_router(client_token))
    return app
