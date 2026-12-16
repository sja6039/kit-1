import pytest

from kit_server.settings import DEFAULT_HOST, DEFAULT_PORT, Settings, SettingsError
from tests.fakes import TEST_TOKEN

TOKEN_ONLY = {"KIT_CLIENT_TOKEN": TEST_TOKEN}


def test_defaults_when_only_the_token_is_set() -> None:
    settings = Settings.from_env(TOKEN_ONLY)

    assert settings.host == DEFAULT_HOST
    assert settings.port == DEFAULT_PORT
    assert settings.client_token == TEST_TOKEN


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


@pytest.mark.parametrize("env", [{}, {"KIT_CLIENT_TOKEN": "   "}])
def test_missing_token_stops_the_server_and_says_how_to_make_one(env: dict[str, str]) -> None:
    with pytest.raises(SettingsError, match=r"KIT_CLIENT_TOKEN is not set.*secrets\.token_urlsafe"):
        Settings.from_env(env)


def test_short_token_is_refused() -> None:
    with pytest.raises(SettingsError, match="at least 32 characters, got 8"):
        Settings.from_env({"KIT_CLIENT_TOKEN": "changeme"})


def test_repr_hides_the_token() -> None:
    assert TEST_TOKEN not in repr(Settings.from_env(TOKEN_ONLY))
