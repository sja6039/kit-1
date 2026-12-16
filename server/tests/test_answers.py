import pytest
from pydantic import ValidationError

from kit_server.answers import Answered, OpenTabAction, Reason


@pytest.mark.parametrize(
    "url", ["http://example.com", "file:///C:/Windows/System32/cmd.exe", "javascript:alert(1)", ""]
)
def test_open_tab_refuses_anything_but_https(url: str) -> None:
    with pytest.raises(ValidationError, match="only accepts https"):
        OpenTabAction(url=url, title="x")


def test_open_tab_accepts_https() -> None:
    assert OpenTabAction(url="https://www.ti.com/lit/ds/symlink/lm358.pdf", title="LM358").url


def test_actions_are_told_apart_by_type() -> None:
    answer = Answered.model_validate(
        {
            "transcript": "q",
            "text": "a",
            "cost_usd": 0,
            "actions": [{"type": "safety", "message": "Unplug it first."}],
        }
    )

    assert answer.actions[0].type == "safety"


def test_reason_codes_match_the_calling_doc() -> None:
    # docs/calling-kit.md#reason-codes lists exactly these; the app depends on them.
    assert {r.value for r in Reason} == {
        "no_speech",
        "audio_unreadable",
        "image_unreadable",
        "budget_reached",
        "claude_refused",
        "claude_unavailable",
    }
