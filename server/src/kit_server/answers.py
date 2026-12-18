"""What Kit can say back: an answer with actions for the app, or a reason it couldn't answer.

These shapes are the `/ask` response contract in docs/calling-kit.md. The API returns them as
they are, and the assistant (M1-03) builds them, so both sides share one definition.
"""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field


class Reason(StrEnum):
    """Why Kit didn't answer. Stable codes: the app and docs/calling-kit.md depend on them."""

    NO_SPEECH = "no_speech"
    AUDIO_UNREADABLE = "audio_unreadable"
    IMAGE_UNREADABLE = "image_unreadable"
    BUDGET_REACHED = "budget_reached"
    CLAUDE_REFUSED = "claude_refused"
    CLAUDE_UNAVAILABLE = "claude_unavailable"


def _https_only(url: str) -> str:
    # Safety rule (PRD F-3): Kit only ever opens https pages, never files, programs or other
    # schemes. Checked here so no code path can build an action that breaks it.
    if not url.startswith("https://"):
        raise ValueError("open_tab only accepts https:// URLs")
    return url


class Box(BaseModel):
    """A labeled box in pixels on the frame the app sent with the question."""

    label: str
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(gt=0)
    h: int = Field(gt=0)


class HighlightAction(BaseModel):
    type: Literal["highlight"] = "highlight"
    boxes: list[Box]


class OpenTabAction(BaseModel):
    type: Literal["open_tab"] = "open_tab"
    url: Annotated[str, AfterValidator(_https_only)]
    title: str


class SafetyAction(BaseModel):
    type: Literal["safety"] = "safety"
    message: str


class SetTimerAction(BaseModel):
    type: Literal["set_timer"] = "set_timer"
    id: str
    label: str
    fire_at: AwareDatetime


class CancelTimerAction(BaseModel):
    type: Literal["cancel_timer"] = "cancel_timer"
    id: str


Action = Annotated[
    HighlightAction | OpenTabAction | SafetyAction | SetTimerAction | CancelTimerAction,
    Field(discriminator="type"),
]


class Source(BaseModel):
    """A web page the answer drew on, from Claude's web search citations."""

    url: Annotated[str, AfterValidator(_https_only)]
    title: str


class Answered(BaseModel):
    answered: Literal[True] = True
    transcript: str
    text: str
    actions: list[Action] = []
    # Pages a web search answer cites; the app shows them with the answer.
    sources: list[Source] = []
    cost_usd: float = Field(ge=0)


class NotAnswered(BaseModel):
    answered: Literal[False] = False
    reason: Reason
    # Written for Sam at the desk: what to do next, not what broke inside.
    message: str


class RunningTimer(BaseModel):
    """A timer the app is keeping, sent with each question so Kit can list or cancel it."""

    id: str = Field(min_length=1, max_length=100)
    label: str = Field(max_length=200)
    fire_at: AwareDatetime
