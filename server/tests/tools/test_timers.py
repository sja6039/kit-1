from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from kit_server.answers import CancelTimerAction, RunningTimer, SetTimerAction
from kit_server.tools.base import ToolInputError
from kit_server.tools.timers import describe, make_cancel_timer, make_set_timer
from tests.tools.situation import SITUATION  # 14:00 New York, 19:00 UTC


def set_timer(delay: int | None = None, at: str | None = None) -> SetTimerAction:
    result = make_set_timer().run(
        {"label": "Check the glue", "delay_seconds": delay, "at_local_time": at}, SITUATION
    )
    (action,) = result.actions
    assert isinstance(action, SetTimerAction)
    assert action.id in result.text
    return action


def test_in_ten_minutes() -> None:
    action = set_timer(delay=600)

    assert action.fire_at == datetime(2026, 12, 17, 19, 10, tzinfo=UTC)
    assert action.label == "Check the glue"
    assert action.id.startswith("t-")


def test_at_six_pm_is_sams_six_pm_in_utc() -> None:
    assert set_timer(at="18:00").fire_at == datetime(2026, 12, 17, 23, 0, tzinfo=UTC)


def test_a_time_already_past_today_means_tomorrow() -> None:
    assert set_timer(at="9:30").fire_at == datetime(2026, 12, 18, 14, 30, tzinfo=UTC)


def test_each_timer_gets_its_own_id() -> None:
    assert set_timer(delay=60).id != set_timer(delay=60).id


@pytest.mark.parametrize(
    ("delay", "at", "why"),
    [
        (None, None, "exactly one"),
        (60, "18:00", "exactly one"),
        (2, None, "5 seconds to 24 hours"),
        (90_000, None, "5 seconds to 24 hours"),
        (None, "6 pm", "HH:MM"),
        (None, "25:00", "HH:MM"),
    ],
)
def test_refuses_what_it_cant_set(delay: int | None, at: str | None, why: str) -> None:
    with pytest.raises(ToolInputError, match=why):
        set_timer(delay=delay, at=at)


def test_cancels_a_running_timer() -> None:
    glue = RunningTimer(
        id="t-1", label="Check the glue", fire_at=SITUATION.now + timedelta(minutes=5)
    )

    result = make_cancel_timer().run({"id": "t-1"}, replace(SITUATION, timers=(glue,)))

    assert result.actions == (CancelTimerAction(id="t-1"),)
    assert "Check the glue" in result.text


def test_refuses_to_cancel_a_timer_that_isnt_running() -> None:
    with pytest.raises(ToolInputError, match="Running: none"):
        make_cancel_timer().run({"id": "t-9"}, SITUATION)


@pytest.mark.parametrize(
    ("later", "said"),
    [
        (timedelta(seconds=45), "14:00, in 45 seconds"),
        (timedelta(minutes=10), "14:10, in 10 minutes"),
        (timedelta(hours=3, minutes=5), "17:05, in 3 h 5 min"),
        (timedelta(hours=11), "01:00 tomorrow, in 11 h 0 min"),
    ],
)
def test_describe(later: timedelta, said: str) -> None:
    assert describe(SITUATION.now + later, SITUATION) == said
