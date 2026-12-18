"""Time zones must load without a system tz database: the CUDA base image has none.

zoneinfo falls back to the `tzdata` package, so it's a dependency (crash on CT 102, 2026-12-17).
"""

import zoneinfo
from collections.abc import Iterator

import pytest

from kit_server.settings import Settings


@pytest.fixture
def no_system_tz_database() -> Iterator[None]:
    zoneinfo.reset_tzpath(to=[])  # what a container without /usr/share/zoneinfo looks like
    zoneinfo.ZoneInfo.clear_cache()
    try:
        yield
    finally:
        zoneinfo.reset_tzpath()
        zoneinfo.ZoneInfo.clear_cache()


@pytest.mark.usefixtures("no_system_tz_database")
@pytest.mark.parametrize("name", ["UTC", "America/New_York"])
def test_zones_load_from_the_tzdata_package(name: str) -> None:
    assert zoneinfo.ZoneInfo(name).key == name


@pytest.mark.usefixtures("no_system_tz_database")
def test_settings_read_kit_timezone_without_a_system_database() -> None:
    settings = Settings.from_env(
        {
            "KIT_CLIENT_TOKEN": "t" * 43,
            "ANTHROPIC_API_KEY": "test-key-not-real",
            "KIT_TIMEZONE": "America/New_York",
        }
    )
    assert settings.timezone.key == "America/New_York"
