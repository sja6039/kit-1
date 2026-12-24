"""set_timer and cancel_timer (PRD F-9). The app keeps the timers; these only produce actions.

Claude sees the running timers and the time at the top of each question (assistant/claude.py),
so listing timers needs no tool.
"""

import re
import secrets
from collections.abc import Mapping
from datetime import UTC, datetime, time, timedelta
from typing import Any

from kit_server.answers import CancelTimerAction, SetTimerAction
from kit_server.tools.base import Situation, Tool, ToolInputError, ToolResult, require_text

MAX_DELAY = timedelta(hours=24)
MIN_DELAY = timedelta(seconds=5)
CLOCK_TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")


def describe(fire_at: datetime, situation: Situation) -> str:
    """'18:10, in 10 minutes', the way Kit says when a timer fires."""
    local = fire_at.astimezone(situation.timezone)
    seconds = round((fire_at - situation.now).total_seconds())
    if seconds < 120:
        delay = f"{seconds} seconds"
    elif seconds < 2 * 3600:
        delay = f"{round(seconds / 60)} minutes"
    else:
        hours, minutes = divmod(round(seconds / 60), 60)
        delay = f"{hours} h {minutes} min"
    day = "" if local.date() == situation.local_now.date() else " tomorrow"
    return f"{local:%H:%M}{day}, in {delay}"


def _fire_at(tool_input: Mapping[str, Any], situation: Situation) -> datetime:
    delay = tool_input.get("delay_seconds")
    at = tool_input.get("at_local_time")
    if (delay is None) == (at is None):
        raise ToolInputError("Give exactly one of delay_seconds or at_local_time.")
    if delay is not None:
        if not isinstance(delay, int | float):
            raise ToolInputError("delay_seconds must be a number.")
        fire_at = situation.now + timedelta(seconds=float(delay))
    else:
        match = CLOCK_TIME.fullmatch(str(at).strip())
        if not match:
            raise ToolInputError("at_local_time must be 24-hour HH:MM, like 18:00.")
        local_now = situation.local_now
        wanted = time(int(match[1]), int(match[2]))
        local = datetime.combine(local_now.date(), wanted, tzinfo=situation.timezone)
        if local <= local_now:
            local = datetime.combine(
                local_now.date() + timedelta(days=1), wanted, tzinfo=situation.timezone
            )
        fire_at = local.astimezone(UTC)
    if not MIN_DELAY <= fire_at - situation.now <= MAX_DELAY:
        raise ToolInputError("Timers can be from 5 seconds to 24 hours away.")
    return fire_at


def make_set_timer() -> Tool:
    def run(tool_input: Mapping[str, Any], situation: Situation) -> ToolResult:
        label = require_text(tool_input, "label", max_length=100)
        fire_at = _fire_at(tool_input, situation)
        timer_id = f"t-{secrets.token_hex(3)}"
        return ToolResult(
            f"Timer {timer_id} set: '{label}' at {describe(fire_at, situation)}.",
            actions=(SetTimerAction(id=timer_id, label=label, fire_at=fire_at),),
        )

    return Tool(
        name="set_timer",
        description=(
            "Start a timer in the desktop app. When it fires, the app shows and speaks the "
            "label, so write the label as the reminder itself, like 'Check the glue'. Use "
            "delay_seconds for 'in 10 minutes', or at_local_time (24-hour HH:MM, Sam's time) "
            "for 'at 6 pm'; set the other to null. From 5 seconds to 24 hours away."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "The reminder, as it will be said."},
                "delay_seconds": {"type": ["integer", "null"]},
                "at_local_time": {"type": ["string", "null"], "description": "HH:MM, 24-hour."},
            },
            "required": ["label", "delay_seconds", "at_local_time"],
            "additionalProperties": False,
        },
        run=run,
        needs_reply=False,
    )


def make_cancel_timer() -> Tool:
    def run(tool_input: Mapping[str, Any], situation: Situation) -> ToolResult:
        timer_id = require_text(tool_input, "id", max_length=100)
        running = {timer.id: timer for timer in situation.timers}
        timer = running.get(timer_id)
        if timer is None:
            known = ", ".join(running) or "none"
            raise ToolInputError(f"No running timer {timer_id!r}. Running: {known}.")
        return ToolResult(f"Cancelled '{timer.label}'.", actions=(CancelTimerAction(id=timer_id),))

    return Tool(
        name="cancel_timer",
        description=(
            "Stop one of the running timers listed at the top of the question, by its id. "
            "If Sam's description matches more than one, ask which."
        ),
        input_schema={
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
            "additionalProperties": False,
        },
        run=run,
        needs_reply=False,
    )
