"""Reads the server's settings from the environment into one typed object.

Values come from `.env` on the homelab (see `.env_example` at the repo root for the names).
Everything else in the server receives a `Settings`; nothing else reads the environment.
"""

from collections.abc import Mapping
from dataclasses import dataclass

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


class SettingsError(ValueError):
    """A setting is missing or invalid. The message names the setting and how to fix it."""


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    client_token: str

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        """Build settings from environment variables, using defaults where a value is unset."""
        return cls(
            host=env.get("KIT_HOST", DEFAULT_HOST),
            port=_parse_port(env.get("KIT_PORT", str(DEFAULT_PORT))),
            client_token=_parse_client_token(env.get("KIT_CLIENT_TOKEN", "")),
        )

    def __repr__(self) -> str:
        # Never print the token, e.g. if settings end up in a log or a traceback.
        return f"Settings(host={self.host!r}, port={self.port}, client_token=<hidden>)"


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
