"""This month's Claude spend, kept in a small file so a restart doesn't reset it (PRD F-7).

The file holds only a month and a dollar amount: no questions, answers or anything personal.
Months are counted in UTC.
"""

import asyncio
import json
import logging
import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


class BudgetLedger:
    def __init__(
        self, path: Path, monthly_cap_usd: float, *, clock: Callable[[], datetime] = _now
    ) -> None:
        self._path = path
        self._cap = monthly_cap_usd
        self._clock = clock
        self._lock = asyncio.Lock()

    @property
    def cap_usd(self) -> float:
        return self._cap

    def _month(self) -> str:
        return self._clock().astimezone(UTC).strftime("%Y-%m")

    def _read(self) -> float:
        """Spend so far this month; 0 for a new month or no file yet."""
        try:
            data = json.loads(self._path.read_text())
        except FileNotFoundError:
            return 0.0
        except (OSError, ValueError) as error:
            # A damaged file must not silently reset the count to zero and let spend run
            # past the cap; stop and say what to do instead.
            raise RuntimeError(
                f"Can't read the budget file {self._path} ({error}). Fix or delete it; "
                "deleting resets this month's count to $0."
            ) from error
        if not isinstance(data, dict) or data.get("month") != self._month():  # pyright: ignore[reportUnknownMemberType]
            return 0.0
        spent = data.get("spent_usd")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        return float(spent) if isinstance(spent, int | float) else 0.0  # pyright: ignore[reportUnknownArgumentType]

    def _write(self, spent: float) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"month": self._month(), "spent_usd": round(spent, 6)}))
        os.replace(temporary, self._path)  # atomic: a crash leaves the old or new file, whole

    async def spent_usd(self) -> float:
        async with self._lock:
            return self._read()

    async def reached(self) -> bool:
        return await self.spent_usd() >= self._cap

    async def add(self, cost_usd: float) -> float:
        """Record a cost; returns the month's new total."""
        async with self._lock:
            total = self._read() + cost_usd
            self._write(total)
        logger.info("budget spent_usd=%.4f cap_usd=%.2f", total, self._cap)
        return total
