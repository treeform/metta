from __future__ import annotations

from mettagrid_sdk.games.cogsguard import CogsguardPromptAdapter, select_cogsguard_learnings
from mettagrid_sdk.sdk import ProgressSnapshot


def test_select_cogsguard_learnings_prioritizes_stalled_objective_guidance() -> None:
    learnings = select_cogsguard_learnings(
        objective="aligner_pressure",
        progress=ProgressSnapshot(
            objective="aligner_pressure",
            summary="pressure stalled: no map-control gain for 28 steps.",
            metrics={"progress_stalled": True, "heart_total": 1},
        ),
        limit=3,
    )

    assert learnings[0].learning_id == "pressure_needs_map_change"
    assert any(learning.learning_id == "single_steering_primitive" for learning in learnings)


def test_cogsguard_prompt_adapter_renders_reference_notes() -> None:
    rendered = CogsguardPromptAdapter().render_reference_notes(
        objective="resource_coverage",
        progress=ProgressSnapshot(
            objective="resource_coverage",
            summary="coverage stalled: 3 resources still missing; no resource gain for 20 steps.",
            metrics={"progress_stalled": True, "heart_total": 0},
        ),
    )

    assert "SCENARIO_PRESETS" in rendered
    assert "aligner-heart-capture" in rendered
    assert "TACTICAL_LEARNINGS" in rendered
    assert "time or resource escape hatch" in rendered
