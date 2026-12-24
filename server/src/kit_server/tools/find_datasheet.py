"""find_datasheet: open a parts search for a part number (PRD F-3).

Free and instant: it opens Digi-Key's search for the part, whose product pages link the
manufacturer's datasheet. It's the fallback when web search finds no datasheet from the maker,
and what Kit opens when Sam wants to see or buy parts. It lists parts; it isn't the datasheet,
and the result tells Claude to say so. See the Decisions in docs/kit-1-design.md.
"""

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from kit_server.answers import OpenTabAction
from kit_server.tools.base import Situation, Tool, ToolInputError, ToolResult, require_text

SEARCH_URL = "https://www.digikey.com/en/products/result?keywords={}"

# Letters and digits with the punctuation part numbers use: NE555P, LM317T, ATMEGA328P-PU,
# 2N2222A, 74HC595N, SN74LVC1G08DBVR, IRF540N, MCP4725A0T-E/CH.
PART_NUMBER = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+/#_-]{1,39}")


def make_find_datasheet() -> Tool:
    def run(tool_input: Mapping[str, Any], _situation: Situation) -> ToolResult:
        part = require_text(tool_input, "part_number", max_length=40)
        if not PART_NUMBER.fullmatch(part):
            raise ToolInputError(
                "part_number should be the marking as printed, like NE555P or ATMEGA328P-PU."
            )
        url = SEARCH_URL.format(quote(part, safe=""))
        return ToolResult(
            f"Opened a Digi-Key parts search for {part} beside the camera view. It lists "
            "matching parts, not the datasheet itself: tell Sam you opened a parts search and "
            "that each part's page links its datasheet. Don't call it the datasheet.",
            actions=(OpenTabAction(url=url, title=f"{part} parts search"),),
        )

    return Tool(
        name="find_datasheet",
        description=(
            "Open a parts search (Digi-Key) for an electronic part, by part number, in a tab "
            "beside Sam's camera view. Free. It lists matching parts, each linking its "
            "datasheet; it is not the datasheet itself. Use it when Sam wants to see or buy the "
            "part, or when web search finds no datasheet from the part's maker. Use the marking "
            "as printed on the part (for example NE555P, LM7805, ATMEGA328P-PU). If the marking "
            "is unclear, say what you can read instead of guessing."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "part_number": {
                    "type": "string",
                    "description": "The part number as printed, without the manufacturer logo.",
                },
            },
            "required": ["part_number"],
            "additionalProperties": False,
        },
        run=run,
        needs_reply=False,
    )
