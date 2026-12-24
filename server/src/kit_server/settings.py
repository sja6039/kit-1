"""Reads the server's settings from the environment into one typed object.

Values come from `.env` on the homelab (see `.env_example` at the repo root for the names).
Everything else in the server receives a `Settings`; nothing else reads the environment.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# 8700: an unprivileged port nothing else on the homelab uses; documented in docs/calling-kit.md.
DEFAULT_PORT = 8700

# 0.0.0.0 listens on every interface of the Kit container, so the desktop on the home network
# can reach it. The container itself is only reachable from the home network.
DEFAULT_HOST = "0.0.0.0"  # noqa: S104


# 32 characters: about 190 bits from `secrets.token_urlsafe(32)` (43 characters), far beyond
# guessing over a home network. Shorter tokens are refused so a placeholder like "changeme"
# can't slip into use.
MIN_CLIENT_TOKEN_LENGTH = 32

HOW_TO_MAKE_ONE = 'Generate one with: python3 -c "import secrets; print(secrets.token_urlsafe(32))"'


DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
DEFAULT_CLAUDE_EFFORT = "low"
CLAUDE_EFFORTS = ("low", "medium", "high", "xhigh", "max")
DEFAULT_MONTHLY_BUDGET_USD = 20.0

# Times Sam says ("at 6 pm") are in this zone. UTC until KIT_TIMEZONE is set; main warns.
DEFAULT_TIMEZONE = "UTC"

# Whisper (M1-02). large-v3 fits the Titan Xp's 12 GB with room to spare. int8 because Pascal
# has no fast float16, and int8 is close to float32 accuracy at a quarter of the memory.
DEFAULT_WHISPER_MODEL = "large-v3"
WHISPER_DEVICES = ("auto", "cuda", "cpu")
DEFAULT_WHISPER_DEVICE = "auto"
DEFAULT_WHISPER_COMPUTE_TYPE = "int8"

# Voice for spoken replies: Sam picked Kokoro's Heart by ear (2026-12-24). Piper voice names
# such as "en_US-lessac-medium" still work.
DEFAULT_VOICE = "kokoro:af_heart"

# Relative to where the server starts (server/ locally, /app in Docker). Git-ignored.
DEFAULT_DATA_DIR = "data"


class SettingsError(ValueError):
    """A setting is missing or invalid. The message names the setting and how to fix it."""


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    client_token: str
    anthropic_api_key: str
    claude_model: str
    claude_effort: str
    monthly_budget_usd: float
    data_dir: Path
    timezone: ZoneInfo
    whisper_model: str
    whisper_device: str
    whisper_compute_type: str
    model_dir: Path
    voice: str

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        """Build settings from environment variables, using defaults where a value is unset."""
        return cls(
            host=env.get("KIT_HOST", DEFAULT_HOST),
            port=_parse_port(env.get("KIT_PORT", str(DEFAULT_PORT))),
            client_token=_parse_client_token(env.get("KIT_CLIENT_TOKEN", "")),
            anthropic_api_key=_parse_api_key(env.get("ANTHROPIC_API_KEY", "")),
            claude_model=env.get("KIT_CLAUDE_MODEL", "").strip() or DEFAULT_CLAUDE_MODEL,
            claude_effort=_parse_effort(env.get("KIT_CLAUDE_EFFORT", "")),
            monthly_budget_usd=_parse_budget(env.get("KIT_MONTHLY_BUDGET_USD", "")),
            data_dir=Path(env.get("KIT_DATA_DIR", "").strip() or DEFAULT_DATA_DIR),
            timezone=_parse_timezone(env.get("KIT_TIMEZONE", "")),
            whisper_model=env.get("KIT_WHISPER_MODEL", "").strip() or DEFAULT_WHISPER_MODEL,
            whisper_device=_parse_whisper_device(env.get("KIT_WHISPER_DEVICE", "")),
            whisper_compute_type=env.get("KIT_WHISPER_COMPUTE_TYPE", "").strip()
            or DEFAULT_WHISPER_COMPUTE_TYPE,
            model_dir=Path(env.get("KIT_MODEL_DIR", "").strip() or DEFAULT_DATA_DIR + "/models"),
            voice=env.get("KIT_VOICE", "").strip() or DEFAULT_VOICE,
        )

    def __repr__(self) -> str:
        # Never print the token or API key, e.g. if settings end up in a log or a traceback.
        return (
            f"Settings(host={self.host!r}, port={self.port}, client_token=<hidden>, "
            f"anthropic_api_key=<hidden>, claude_model={self.claude_model!r}, "
            f"claude_effort={self.claude_effort!r}, "
            f"monthly_budget_usd={self.monthly_budget_usd}, data_dir={str(self.data_dir)!r}, "
            f"timezone={self.timezone.key!r}, whisper_model={self.whisper_model!r}, "
            f"whisper_device={self.whisper_device!r}, "
            f"whisper_compute_type={self.whisper_compute_type!r}, "
            f"model_dir={str(self.model_dir)!r}, voice={self.voice!r})"
        )


def _parse_api_key(raw: str) -> str:
    key = raw.strip()
    if not key:
        raise SettingsError(
            "ANTHROPIC_API_KEY is not set. Create a key in the Claude Console "
            "(platform.claude.com, API keys) and put it in the server's .env."
        )
    return key


def _parse_effort(raw: str) -> str:
    effort = raw.strip() or DEFAULT_CLAUDE_EFFORT
    if effort not in CLAUDE_EFFORTS:
        raise SettingsError(
            f"KIT_CLAUDE_EFFORT must be one of {', '.join(CLAUDE_EFFORTS)}, got {effort!r}."
        )
    return effort


def _parse_budget(raw: str) -> float:
    if not raw.strip():
        return DEFAULT_MONTHLY_BUDGET_USD
    try:
        budget = float(raw)
    except ValueError:
        raise SettingsError(
            f"KIT_MONTHLY_BUDGET_USD must be a number of dollars, got {raw!r}."
        ) from None
    if not math.isfinite(budget) or budget <= 0:
        raise SettingsError(f"KIT_MONTHLY_BUDGET_USD must be more than 0, got {raw!r}.")
    return budget


def _parse_client_token(raw: str) -> str:
    token = raw.strip()
    if not token:
        raise SettingsError(f"KIT_CLIENT_TOKEN is not set. {HOW_TO_MAKE_ONE}")
    if len(token) < MIN_CLIENT_TOKEN_LENGTH:
        raise SettingsError(
            f"KIT_CLIENT_TOKEN must be at least {MIN_CLIENT_TOKEN_LENGTH} characters, "
            f"got {len(token)}. {HOW_TO_MAKE_ONE}"
        )
    return token


def _parse_port(raw: str) -> int:
    try:
        port = int(raw)
    except ValueError:
        raise SettingsError(f"KIT_PORT must be a whole number, got {raw!r}.") from None
    if not 1 <= port <= 65535:
        raise SettingsError(f"KIT_PORT must be between 1 and 65535, got {port}.")
    return port


def _parse_timezone(raw: str) -> ZoneInfo:
    name = raw.strip() or DEFAULT_TIMEZONE
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise SettingsError(
            f"KIT_TIMEZONE {name!r} isn't a time zone. Use a name like America/Chicago "
            "or Europe/London."
        ) from error


def _parse_whisper_device(raw: str) -> str:
    device = raw.strip() or DEFAULT_WHISPER_DEVICE
    if device not in WHISPER_DEVICES:
        raise SettingsError(
            f"KIT_WHISPER_DEVICE must be one of {', '.join(WHISPER_DEVICES)}, got {device!r}."
        )
    return device
