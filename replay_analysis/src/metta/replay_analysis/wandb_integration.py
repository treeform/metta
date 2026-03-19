from __future__ import annotations

from typing import Any


class WandbMetricsCollector:
    def __init__(self, _mcp_client: Any) -> None:
        pass

    def collect_training_context(self, _run_name: str, _replay_timestamp_step: int) -> dict[str, Any]:
        return {}


class TrainingProgressionAnalyzer:
    def analyze_training_progression(
        self,
        _wandb_context: dict[str, Any],
        _behavioral_analysis: dict[str, Any],
    ) -> dict[str, Any]:
        return {}
