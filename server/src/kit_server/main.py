"""Entry point: wiring only. Reads settings, builds the app, starts the web server."""

import logging
import os
from importlib.metadata import version

import uvicorn

from kit_server.api.app import create_app
from kit_server.placeholders import PlaceholderAssistant, PlaceholderTranscriber
from kit_server.settings import Settings


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env(os.environ)
    app = create_app(
        version=version("kit-server"),
        client_token=settings.client_token,
        transcriber=PlaceholderTranscriber(),  # Whisper in M1-02
        assistant=PlaceholderAssistant(),  # Claude in M1-03
    )
    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    run()
