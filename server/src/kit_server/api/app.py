"""Builds the HTTP app. Routes are added here as their tickets land (see docs/build-plan.md)."""

from typing import Literal, TypedDict

from fastapi import FastAPI


class Health(TypedDict):
    status: Literal["ok"]
    version: str


def create_app(version: str) -> FastAPI:
    """Create the Kit HTTP app. `version` is reported by /health so deploys can be checked."""
    app = FastAPI(title="KIT-1 server", version=version)

    @app.get("/health")
    def health() -> Health:  # pyright: ignore[reportUnusedFunction]  # registered by decorator
        # No auth on purpose: it reveals nothing but the version, and lets Docker and the
        # desktop app check the server is up before sending a question.
        return {"status": "ok", "version": version}

    return app
