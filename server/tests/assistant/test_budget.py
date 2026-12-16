import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from kit_server.assistant.budget import BudgetLedger


class Clock:
    def __init__(self, when: datetime) -> None:
        self.when = when

    def __call__(self) -> datetime:
        return self.when


def at(month: int, day: int = 15) -> Clock:
    return Clock(datetime(2026, month, day, tzinfo=UTC))


async def test_starts_at_zero_without_a_file(tmp_path: Path) -> None:
    ledger = BudgetLedger(tmp_path / "budget.json", 20, clock=at(12))

    assert await ledger.spent_usd() == 0
    assert not await ledger.reached()


async def test_adds_up_and_survives_a_restart(tmp_path: Path) -> None:
    path = tmp_path / "data" / "budget.json"
    await BudgetLedger(path, 20, clock=at(12)).add(1.25)
    await BudgetLedger(path, 20, clock=at(12)).add(0.75)

    assert await BudgetLedger(path, 20, clock=at(12)).spent_usd() == pytest.approx(2.0)
    assert json.loads(path.read_text()) == {"month": "2026-12", "spent_usd": 2.0}


async def test_reached_at_the_cap(tmp_path: Path) -> None:
    ledger = BudgetLedger(tmp_path / "budget.json", 5, clock=at(12))
    await ledger.add(5)

    assert await ledger.reached()


async def test_a_new_month_starts_from_zero(tmp_path: Path) -> None:
    clock = at(11, 30)
    ledger = BudgetLedger(tmp_path / "budget.json", 5, clock=clock)
    await ledger.add(5)
    clock.when = datetime(2026, 12, 1, tzinfo=UTC)

    assert await ledger.spent_usd() == 0
    assert not await ledger.reached()


async def test_a_damaged_file_stops_rather_than_resetting(tmp_path: Path) -> None:
    path = tmp_path / "budget.json"
    path.write_text("{not json")

    with pytest.raises(RuntimeError, match="Fix or delete it"):
        await BudgetLedger(path, 20, clock=at(12)).spent_usd()
