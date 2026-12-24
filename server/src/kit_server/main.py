"""Entry point: wiring only. Reads settings, builds the app, starts the web server."""

import logging
import os
from importlib.metadata import version

import anthropic
import uvicorn

from kit_server.api.app import create_app
from kit_server.assistant.budget import BudgetLedger
from kit_server.assistant.claude import ClaudeAssistant, ClaudeConfig
from kit_server.assistant.memory import ForgettingHistory, SessionMemory
from kit_server.assistant.recording import RecordingAssistant
from kit_server.settings import Settings
from kit_server.speech.voice import Speaker, VoiceConfig, load_voice_model
from kit_server.speech.whisper import FasterWhisperModel, WhisperConfig, WhisperTranscriber
from kit_server.storage.history import HistoryStore
from kit_server.storage.notebook import NotebookStore
from kit_server.tools.kit import make_kit_toolbox

# A spoken question shouldn't wait longer than this for Claude; one retry on a blip.
CLAUDE_TIMEOUT = anthropic.Timeout(30.0, connect=5.0)
CLAUDE_MAX_RETRIES = 1


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env(os.environ)
    if "KIT_TIMEZONE" not in os.environ:
        logging.getLogger(__name__).warning(
            "KIT_TIMEZONE isn't set, so 'at 6 pm' means 6 pm UTC. Set it in .env."
        )
    # Load Whisper before serving, so the first question isn't the one that waits for it.
    transcriber = WhisperTranscriber(
        FasterWhisperModel(
            WhisperConfig(
                model=settings.whisper_model,
                device=settings.whisper_device,
                compute_type=settings.whisper_compute_type,
                model_dir=settings.model_dir,
            )
        )
    )
    speaker = Speaker(
        load_voice_model(VoiceConfig(voice=settings.voice, model_dir=settings.model_dir))
    )
    history = HistoryStore(settings.data_dir / "kit.db")
    notebook = NotebookStore(settings.data_dir / "kit.db")
    memory = SessionMemory()  # earlier questions, for follow-ups; text only, never on disk
    claude = ClaudeAssistant(
        anthropic.AsyncAnthropic(
            api_key=settings.anthropic_api_key,
            timeout=CLAUDE_TIMEOUT,
            max_retries=CLAUDE_MAX_RETRIES,
        ),
        ClaudeConfig(
            model=settings.claude_model,
            effort=settings.claude_effort,
            timezone=settings.timezone,
        ),
        BudgetLedger(settings.data_dir / "budget.json", settings.monthly_budget_usd),
        make_kit_toolbox(notebook),
        memory=memory,
    )
    assistant = RecordingAssistant(claude, history)
    app = create_app(
        version=version("kit-server"),
        client_token=settings.client_token,
        transcriber=transcriber,
        assistant=assistant,
        history=ForgettingHistory(history, memory),
        speaker=speaker,
        notebook=notebook,
    )
    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    run()
