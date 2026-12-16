"""Entry point: wiring only. Reads settings, builds the app, starts the web server."""

import os
from importlib.metadata import version

import uvicorn

from kit_server.api.app import create_app
from kit_server.settings import Settings


def run() -> None:
    settings = Settings.from_env(os.environ)
    app = create_app(version=version("kit-server"))
    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    run()
