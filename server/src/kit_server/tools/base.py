"""What a tool is, and the toolbox the Claude loop asks to run them."""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from anthropic.types.beta import BetaToolParam, BetaToolUnionParam, BetaWebSearchTool20260318Param

from kit_server.answers import Action, RunningTimer

logger = logging.getLogger(__name__)

MAX_URL_LENGTH = 2_000


class ToolInputError(ValueError):
    """The input can't be used. The message goes back to Claude, so it says how to fix it."""


@dataclass(frozen=True)
class ToolResult:
    """What Claude reads back, plus any actions for the app (docs/calling-kit.md#actions)."""

    text: str
    actions: tuple[Action, ...] = ()
    is_error: bool = False


@dataclass(frozen=True)
class FrameGeometry:
    """The camera frame that came with the question: Claude's boxes are in `sent` pixels."""

    sent: tuple[int, int]  # the image Claude was sent (fitted to its limits)
    original: tuple[int, int]  # the camera frame as the app showed it


@dataclass(frozen=True)
class Situation:
    """What a tool may need to know about the moment of the question."""

    now: datetime  # aware, UTC
    timezone: ZoneInfo  # Sam's, for "at 6 pm"
    timers: tuple[RunningTimer, ...] = ()  # running in the app when Sam asked
    frame: FrameGeometry | None = None  # None when the camera was off

    @property
    def local_now(self) -> datetime:
        return self.now.astimezone(self.timezone)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    run: Callable[[Mapping[str, Any], Situation], ToolResult]
    # False for tools that only do something in the app (draw boxes, open a tab): when Claude
    # has already written its answer in the same turn, Kit can finish without sending the
    # results back, saving a round trip. A failed call is always sent back.
    needs_reply: bool = True

    def definition(self) -> BetaToolParam:
        # strict: the API guarantees the input matches the schema; run() still checks values.
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
            "strict": True,
        }


@dataclass(frozen=True)
class Toolbox:
    """Kit's own tools, and how many Anthropic web searches one question may make (0 = off)."""

    tools: Sequence[Tool] = ()
    web_searches_per_question: int = 0
    # Extra facts for each question's [Kit] line, like the current project. Blocking.
    context: Callable[[], str] | None = None
    _by_name: dict[str, Tool] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_by_name", {tool.name: tool for tool in self.tools})

    def definitions(self) -> list[BetaToolUnionParam]:
        definitions: list[BetaToolUnionParam] = [tool.definition() for tool in self.tools]
        if self.web_searches_per_question > 0:
            search: BetaWebSearchTool20260318Param = {
                "type": "web_search_20260318",
                "name": "web_search",
                "max_uses": self.web_searches_per_question,
                # Direct calls: a spoken answer can't wait for a filtering sandbox, and Kit's
                # searches are one or two lookups (Decision in docs/kit-1-design.md).
                "allowed_callers": ["direct"],
            }
            definitions.append(search)
        return definitions

    def needs_reply(self, name: str) -> bool:
        """Whether Claude must see this tool's result before answering (unknown tools do)."""
        tool = self._by_name.get(name)
        return tool is None or tool.needs_reply

    def run(self, name: str, tool_input: Mapping[str, Any], situation: Situation) -> ToolResult:
        tool = self._by_name.get(name)
        if tool is None:
            return ToolResult(f"Unknown tool {name!r}.", is_error=True)
        try:
            return tool.run(tool_input, situation)
        except ToolInputError as error:
            return ToolResult(str(error), is_error=True)
        except Exception:
            # Inputs can carry what Sam said, so log the tool name only.
            logger.exception("tool %s failed", name)
            return ToolResult(f"The {name} tool failed. Answer without it.", is_error=True)


def require_text(tool_input: Mapping[str, Any], key: str, *, max_length: int) -> str:
    value = tool_input.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ToolInputError(f"{key} is required.")
    value = value.strip()
    if len(value) > max_length:
        raise ToolInputError(f"{key} is longer than {max_length} characters.")
    return value


def safe_https_url(raw: str) -> str:
    """The URL if Kit may open it (PRD F-3, CLAUDE.md rule 6), else ToolInputError."""
    url = raw.strip()
    if len(url) > MAX_URL_LENGTH:
        raise ToolInputError("That URL is too long to open.")
    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise ToolInputError("URLs can't contain spaces or control characters.")
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError as error:
        raise ToolInputError("That isn't a valid URL.") from error
    # Checked on the text itself too: the app and the answer contract match "https://" exactly.
    if parts.scheme != "https" or not url.startswith("https://"):
        raise ToolInputError("Kit only opens https:// pages.")
    if not host:
        raise ToolInputError("That URL has no host.")
    if parts.username is not None or parts.password is not None:
        raise ToolInputError("Kit doesn't open URLs with a username or password in them.")
    return url
