from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from kit_server.tools.base import Situation

# 14:00 in Sam's (made-up for tests) zone on a Thursday in December.
SITUATION = Situation(
    now=datetime(2026, 12, 17, 19, 0, tzinfo=UTC), timezone=ZoneInfo("America/New_York")
)
