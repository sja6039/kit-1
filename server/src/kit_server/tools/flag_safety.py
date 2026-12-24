"""flag_safety: a risk Sam should hear before the answer (PRD F-8).

The app shows it as a callout above the answer and speaks it first (Decision "safety notes
are a separate action" in docs/kit-1-design.md).
"""

from collections.abc import Mapping
from typing import Any

from kit_server.answers import SafetyAction
from kit_server.tools.base import Situation, Tool, ToolResult, require_text

MAX_MESSAGE_LENGTH = 200


def make_flag_safety() -> Tool:
    def run(tool_input: Mapping[str, Any], _situation: Situation) -> ToolResult:
        note = require_text(tool_input, "message", max_length=MAX_MESSAGE_LENGTH)
        return ToolResult(
            "Shown and spoken before your answer; don't repeat it in the answer.",
            actions=(SafetyAction(message=note),),
        )

    return Tool(
        name="flag_safety",
        description=(
            "Warn Sam about a real risk to him or his equipment, before your answer: mains "
            "voltage, a damaged, puffed or shorted lithium battery, an LED without a series "
            "resistor, an electrolytic capacitor in backwards, soldering fumes or a hot iron, "
            "and similar. Call it once, with one short spoken sentence that says what to do, "
            "like 'Unplug it first: that board has mains voltage on it.' Call it even when "
            "the question was about something else. Don't call it when there's no real risk."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "One short sentence: the risk and what to do about it.",
                },
            },
            "required": ["message"],
            "additionalProperties": False,
        },
        run=run,
        needs_reply=False,
    )
