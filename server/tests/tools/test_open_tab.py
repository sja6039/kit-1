import pytest

from kit_server.tools.base import Toolbox, ToolInputError, safe_https_url
from kit_server.tools.open_tab import make_open_tab
from tests.tools.situation import SITUATION


def test_opens_an_https_page_with_its_title() -> None:
    result = make_open_tab().run(
        {"url": "https://www.ti.com/lit/ds/symlink/ne555.pdf", "title": "NE555 datasheet"},
        SITUATION,
    )

    assert not result.is_error
    assert [a.model_dump() for a in result.actions] == [
        {
            "type": "open_tab",
            "url": "https://www.ti.com/lit/ds/symlink/ne555.pdf",
            "title": "NE555 datasheet",
        }
    ]


def test_a_missing_title_becomes_the_host() -> None:
    result = make_open_tab().run({"url": "https://learn.adafruit.com/x", "title": " "}, SITUATION)

    assert result.actions[0].model_dump()["title"] == "learn.adafruit.com"


@pytest.mark.parametrize(
    ("url", "why"),
    [
        ("http://example.com", "https"),
        ("file:///C:/Windows/System32/calc.exe", "https"),
        ("javascript:alert(1)", "https"),
        ("HTTPS://example.com", "https"),
        ("https://", "no host"),
        ("https://user:pass@example.com", "username"),
        ("https://example.com/a b", "spaces"),
        ("https://example.com/\x07", "control"),
        ("https://[::1", "valid"),
        ("https://example.com/" + "a" * 2_000, "too long"),
    ],
)
def test_refuses_anything_but_a_plain_https_url(url: str, why: str) -> None:
    with pytest.raises(ToolInputError, match=why):
        safe_https_url(url)


def test_refusals_reach_claude_as_errors_without_actions() -> None:
    result = Toolbox(tools=[make_open_tab()]).run(
        "open_tab", {"url": "ftp://x", "title": "x"}, SITUATION
    )

    assert result.is_error
    assert result.actions == ()
