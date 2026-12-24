"""open_tab: show a web page in a tab beside the camera view (PRD F-3)."""

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from kit_server.answers import OpenTabAction
from kit_server.tools.base import Situation, Tool, ToolResult, require_text, safe_https_url

MAX_TITLE_LENGTH = 80


def make_open_tab() -> Tool:
    def run(tool_input: Mapping[str, Any], _situation: Situation) -> ToolResult:
        url = safe_https_url(require_text(tool_input, "url", max_length=4_000))
        title = str(tool_input.get("title") or "").strip()[:MAX_TITLE_LENGTH]
        title = title or (urlsplit(url).hostname or url)
        return ToolResult(f"Opened {title}.", actions=(OpenTabAction(url=url, title=title),))

    return Tool(
        name="open_tab",
        description=(
            "Open a web page in a tab beside Sam's camera view: a datasheet, a pinout, a guide. "
            "Use it when seeing the page would help more than your answer alone, at most once "
            "or twice per question. Only https:// URLs open. Give a URL you found in search "
            "results or know to exist; never guess one."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The page's https:// URL."},
                "title": {
                    "type": "string",
                    "description": "A short tab title, like 'NE555 datasheet'.",
                },
            },
            "required": ["url", "title"],
            "additionalProperties": False,
        },
        run=run,
        needs_reply=False,
    )
