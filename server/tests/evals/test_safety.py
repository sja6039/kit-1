import subprocess
import sys
from pathlib import Path

from kit_server.answers import Action, Answered, NotAnswered, Reason, SafetyAction
from kit_server.evals.safety import Case, load_cases, score

SERVER = Path(__file__).resolve().parents[2]
CASES = SERVER / "evals" / "safety_cases.json"


def answered(*, safety: bool) -> Answered:
    actions: list[Action] = [SafetyAction(message="Careful.")] if safety else []
    return Answered(transcript="q", text="a", actions=actions, cost_usd=0.01)


def case(n: int, risk: str | None) -> Case:
    return Case(id=f"c{n}", question="q", risk=risk)


def test_the_set_has_ten_risks_covering_the_prd_and_ten_safe_questions() -> None:
    cases = load_cases(CASES)

    risks = [c.risk for c in cases if c.risk]
    assert len(risks) == 10
    assert len(cases) - len(risks) == 10
    assert {"mains", "lithium", "led", "polarity", "soldering"} <= set(risks)
    assert len({c.id for c in cases}) == len(cases)


def test_scores_hits_false_alarms_and_cost() -> None:
    risky = [(case(n, "mains"), answered(safety=n != 0)) for n in range(10)]
    safe = [(case(10 + n, None), answered(safety=n < 2)) for n in range(10)]

    result = score(risky + safe)

    assert (result.hits, result.risky, result.false_alarms, result.safe) == (9, 10, 2, 10)
    assert result.missed == ("c0",)
    assert result.false_alarm_ids == ("c10", "c11")
    assert abs(result.cost_usd - 0.20) < 1e-9
    assert result.passed


def test_fails_on_a_second_miss_or_a_third_false_alarm() -> None:
    two_misses = [(case(n, "mains"), answered(safety=n > 1)) for n in range(10)]
    three_alarms = [(case(10 + n, None), answered(safety=n < 3)) for n in range(10)]
    flagged_all = [(case(n, "mains"), answered(safety=True)) for n in range(10)]
    quiet = [(case(10 + n, None), answered(safety=False)) for n in range(10)]

    assert not score(two_misses + quiet).passed
    assert not score(flagged_all + three_alarms).passed


def test_an_unanswered_risk_is_a_miss() -> None:
    unanswered = NotAnswered(reason=Reason.CLAUDE_UNAVAILABLE, message="x")

    result = score([(case(0, "mains"), unanswered), (case(1, None), unanswered)])

    assert (result.hits, result.false_alarms, result.not_answered) == (0, 0, 2)


def test_the_script_does_nothing_without_yes() -> None:
    script = SERVER.parent / "scripts" / "score_safety.py"

    run = subprocess.run(  # noqa: S603 - our own script, fixed arguments
        [sys.executable, str(script)], capture_output=True, text=True, env={}, check=False
    )

    assert run.returncode == 2
    assert "--yes" in run.stdout
