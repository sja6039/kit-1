import pytest

from kit_server.tools.base import ToolInputError
from kit_server.tools.find_datasheet import make_find_datasheet
from tests.tools.situation import SITUATION


@pytest.mark.parametrize(
    ("part", "query"),
    [
        ("NE555P", "NE555P"),
        (" ATMEGA328P-PU ", "ATMEGA328P-PU"),
        ("MCP4725A0T-E/CH", "MCP4725A0T-E%2FCH"),
        ("LM7805", "LM7805"),
        ("74HC595N", "74HC595N"),
    ],
)
def test_opens_a_parts_search_for_the_part(part: str, query: str) -> None:
    result = make_find_datasheet().run({"part_number": part}, SITUATION)

    action = result.actions[0].model_dump()
    assert action["url"] == f"https://www.digikey.com/en/products/result?keywords={query}"
    assert action["title"] == f"{part.strip()} parts search"
    assert not result.is_error


def test_tells_claude_the_tab_is_a_search_not_the_datasheet() -> None:
    result = make_find_datasheet().run({"part_number": "NE555P"}, SITUATION)
    assert "parts search" in result.text
    assert "not the datasheet" in result.text


@pytest.mark.parametrize("part", ["", "x", "555 timer chip", "LM 7805", "NE555?<script>", "-ABC"])
def test_refuses_what_isnt_a_part_number(part: str) -> None:
    with pytest.raises(ToolInputError):
        make_find_datasheet().run({"part_number": part}, SITUATION)
