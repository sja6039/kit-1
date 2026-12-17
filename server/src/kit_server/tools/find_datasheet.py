"""find_datasheet: open the datasheet listing for a part number (PRD F-3).

Free and instant: it opens Digi-Key's search for the part, whose product pages link the
manufacturer's datasheet. Claude uses web search (which costs money) only when this isn't
enough. See the Decision in docs/kit-1-design.md.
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
            f"Opened Digi-Key's listing for {part}; each product there links its datasheet. "
            "Tell Sam it's open beside the camera view.",
            actions=(OpenTabAction(url=url, title=f"{part} datasheet"),),
        )

    return Tool(
        name="find_datasheet",
        description=(
            "Open the datasheet listing for an electronic part, by part number, in a tab beside "
            "Sam's camera view. Free and instant; prefer it to web search for datasheets. Use "
            "the marking as printed on the part (for example NE555P, LM7805, ATMEGA328P-PU). If "
            "the marking is unclear, say what you can read instead of guessing."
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
    )
