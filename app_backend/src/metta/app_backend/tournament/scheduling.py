from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta


async def run_at_time(
    hour_utc: int,
    last_run: datetime | None,
    fn: Callable[[], Awaitable[None]],
) -> bool:
    if last_run is None:
        return False

    next_trigger = last_run.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
    if next_trigger <= last_run:
        next_trigger += timedelta(days=1)

    if datetime.now(UTC) >= next_trigger:
        await fn()
        return True
    return False
