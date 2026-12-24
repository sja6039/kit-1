from pathlib import Path

import pytest

from kit_server.settings import DEFAULT_HOST, DEFAULT_PORT, Settings, SettingsError
from tests.fakes import TEST_TOKEN

TOKEN_ONLY = {"KIT_CLIENT_TOKEN": TEST_TOKEN, "ANTHROPIC_API_KEY": "test-key-not-real"}


def test_defaults_when_only_the_secrets_are_set() -> None:
    settings = Settings.from_env(TOKEN_ONLY)

    assert settings.host == DEFAULT_HOST
    assert settings.port == DEFAULT_PORT
    assert settings.client_token == TEST_TOKEN
    assert settings.claude_model == "claude-opus-5-5"
    assert settings.claude_effort == "low"
    assert settings.monthly_budget_usd == 20.0
    assert settings.data_dir == Path("data")


def test_reads_values_from_the_environment() -> None:
    settings = Settings.from_env({**TOKEN_ONLY, "KIT_HOST": "127.0.0.1", "KIT_PORT": "9000"})

    assert settings.host == "127.0.0.1"
    assert settings.port == 9000


@pytest.mark.parametrize("raw", ["abc", "", "80.5"])
def test_port_that_is_not_a_number_names_the_setting(raw: str) -> None:
    with pytest.raises(SettingsError, match="KIT_PORT must be a whole number"):
        Settings.from_env({**TOKEN_ONLY, "KIT_PORT": raw})


@pytest.mark.parametrize("raw", ["0", "65536", "-1"])
def test_port_out_of_range_names_the_setting(raw: str) -> None:
    with pytest.raises(SettingsError, match="KIT_PORT must be between 1 and 65535"):
        Settings.from_env({**TOKEN_ONLY, "KIT_PORT": raw})


@pytest.mark.parametrize("token", [None, "   "])
def test_missing_token_stops_the_server_and_says_how_to_make_one(token: str | None) -> None:
    env = {"ANTHROPIC_API_KEY": "k"} | ({} if token is None else {"KIT_CLIENT_TOKEN": token})

    with pytest.raises(SettingsError, match=r"KIT_CLIENT_TOKEN is not set.*secrets\.token_urlsafe"):
        Settings.from_env(env)


def test_short_token_is_refused() -> None:
    with pytest.raises(SettingsError, match="at least 32 characters, got 8"):
        Settings.from_env({**TOKEN_ONLY, "KIT_CLIENT_TOKEN": "changeme"})


def test_repr_hides_the_secrets() -> None:
    shown = repr(Settings.from_env(TOKEN_ONLY))

    assert TEST_TOKEN not in shown
    assert "test-key-not-real" not in shown


def test_missing_api_key_says_where_to_get_one() -> None:
    with pytest.raises(SettingsError, match=r"ANTHROPIC_API_KEY is not set.*Claude Console"):
        Settings.from_env({"KIT_CLIENT_TOKEN": TEST_TOKEN})


def test_reads_claude_and_budget_settings() -> None:
    settings = Settings.from_env(
        {
            **TOKEN_ONLY,
            "KIT_CLAUDE_MODEL": "claude-opus-5",
            "KIT_CLAUDE_EFFORT": "medium",
            "KIT_MONTHLY_BUDGET_USD": "7.5",
            "KIT_DATA_DIR": "/srv/kit",
        }
    )

    assert settings.claude_model == "claude-opus-5"
    assert settings.claude_effort == "medium"
    assert settings.monthly_budget_usd == 7.5
    assert settings.data_dir == Path("/srv/kit")


def test_unknown_effort_lists_the_choices() -> None:
    with pytest.raises(SettingsError, match="one of low, medium, high, xhigh, max"):
        Settings.from_env({**TOKEN_ONLY, "KIT_CLAUDE_EFFORT": "turbo"})


@pytest.mark.parametrize("raw", ["abc", "0", "-5", "nan", "inf"])
def test_bad_budget_is_refused(raw: str) -> None:
    with pytest.raises(SettingsError, match="KIT_MONTHLY_BUDGET_USD"):
        Settings.from_env({**TOKEN_ONLY, "KIT_MONTHLY_BUDGET_USD": raw})


def test_timezone_defaults_to_utc_and_accepts_iana_names() -> None:
    assert Settings.from_env(TOKEN_ONLY).timezone.key == "UTC"
    assert (
        Settings.from_env(TOKEN_ONLY | {"KIT_TIMEZONE": "America/Chicago"}).timezone.key
        == "America/Chicago"
    )


def test_an_unknown_timezone_is_refused_by_name() -> None:
    with pytest.raises(SettingsError, match="KIT_TIMEZONE 'Mars/Olympus'"):
        Settings.from_env(TOKEN_ONLY | {"KIT_TIMEZONE": "Mars/Olympus"})


def test_whisper_defaults_suit_the_titan_xp() -> None:
    settings = Settings.from_env(TOKEN_ONLY)
    assert settings.whisper_model == "large-v3"
    assert settings.whisper_device == "auto"
    assert settings.whisper_compute_type == "int8"
    assert str(settings.model_dir) == "data/models"


def test_reads_whisper_settings() -> None:
    settings = Settings.from_env(
        TOKEN_ONLY
        | {
            "KIT_WHISPER_MODEL": "base.en",
            "KIT_WHISPER_DEVICE": "cpu",
            "KIT_WHISPER_COMPUTE_TYPE": "float32",
            "KIT_MODEL_DIR": "/models",
        }
    )
    assert (settings.whisper_model, settings.whisper_device) == ("base.en", "cpu")
    assert settings.whisper_compute_type == "float32"
    assert str(settings.model_dir) == "/models"


def test_voice_defaults_to_kokoro_heart_and_can_be_changed() -> None:
    assert Settings.from_env(TOKEN_ONLY).voice == "kokoro:af_heart"
    assert (
        Settings.from_env(TOKEN_ONLY | {"KIT_VOICE": "en_US-amy-medium"}).voice
        == "en_US-amy-medium"
    )


def test_unknown_whisper_device_lists_the_choices() -> None:
    with pytest.raises(SettingsError, match="KIT_WHISPER_DEVICE must be one of auto, cuda, cpu"):
        Settings.from_env(TOKEN_ONLY | {"KIT_WHISPER_DEVICE": "gpu"})
