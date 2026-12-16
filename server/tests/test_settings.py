import pytest

from kit_server.settings import DEFAULT_HOST, DEFAULT_PORT, Settings, SettingsError


def test_defaults_when_nothing_is_set() -> None:
    settings = Settings.from_env({})

    assert settings.host == DEFAULT_HOST
    assert settings.port == DEFAULT_PORT


def test_reads_values_from_the_environment() -> None:
    settings = Settings.from_env({"KIT_HOST": "127.0.0.1", "KIT_PORT": "9000"})

    assert settings.host == "127.0.0.1"
    assert settings.port == 9000


@pytest.mark.parametrize("raw", ["abc", "", "80.5"])
def test_port_that_is_not_a_number_names_the_setting(raw: str) -> None:
    with pytest.raises(SettingsError, match="KIT_PORT must be a whole number"):
        Settings.from_env({"KIT_PORT": raw})


@pytest.mark.parametrize("raw", ["0", "65536", "-1"])
def test_port_out_of_range_names_the_setting(raw: str) -> None:
    with pytest.raises(SettingsError, match="KIT_PORT must be between 1 and 65535"):
        Settings.from_env({"KIT_PORT": raw})
