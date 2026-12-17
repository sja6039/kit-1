import logging
from collections.abc import Mapping
from typing import Any

import pytest

from kit_server.tools.base import Situation, Tool, Toolbox, ToolResult
from tests.tools.situation import SITUATION


def broken(_input: Mapping[str, Any], _situation: Situation) -> ToolResult:
    raise RuntimeError("Sam's secret question")


BROKEN = Tool(name="broken", description="", input_schema={"type": "object"}, run=broken)


def test_an_unknown_tool_is_an_error_for_claude() -> None:
    result = Toolbox().run("nope", {}, SITUATION)

    assert result.is_error
    assert "nope" in result.text


def test_a_crashing_tool_is_an_error_and_logs_no_input(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.ERROR):
        result = Toolbox(tools=[BROKEN]).run("broken", {"q": "Sam's secret question"}, SITUATION)

    assert result.is_error
    assert "tool broken failed" in caplog.text
    assert "secret" not in result.text


def test_no_web_search_unless_asked() -> None:
    assert Toolbox(tools=[BROKEN]).definitions() == [
        {"name": "broken", "description": "", "input_schema": {"type": "object"}, "strict": True}
    ]
