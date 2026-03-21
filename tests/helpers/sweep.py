from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from metta.adaptive.models import RunInfo


def make_run(
    run_id: str,
    *,
    summary: dict[str, Any] | None = None,
    started_training: bool = True,
    completed_training: bool = False,
    started_eval: bool = False,
    evaluated: bool = False,
) -> RunInfo:
    now = datetime.now(timezone.utc)
    return RunInfo(
        run_id=run_id,
        created_at=now,
        last_updated_at=now,
        has_started_training=started_training,
        has_completed_training=completed_training,
        has_started_eval=started_eval,
        has_been_evaluated=evaluated,
        has_failed=False,
        summary=summary,
    )
