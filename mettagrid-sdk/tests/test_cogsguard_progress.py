from __future__ import annotations

from mettagrid_sdk.games.cogsguard.progress import CogsguardProgressTracker
from mettagrid_sdk.sdk import (
    GridPosition,
    MettagridState,
    ProgressSnapshot,
    SelfState,
    SemanticEntity,
    SemanticEvent,
    TeamSummary,
)


def _build_state(
    *,
    step: int,
    shared_inventory: dict[str, int] | None = None,
    self_inventory: dict[str, int] | None = None,
    junction_owners: list[str] | None = None,
    enemy_agents: int = 0,
    recent_events: list[SemanticEvent] | None = None,
) -> MettagridState:
    visible_entities: list[SemanticEntity] = []
    for index, owner in enumerate([] if junction_owners is None else junction_owners):
        disposition = "neutral" if owner == "neutral" else ("friendly" if owner == "cogs" else "enemy")
        visible_entities.append(
            SemanticEntity(
                entity_id=f"junction-{index}",
                entity_type="junction",
                position=GridPosition(x=index + 1, y=0),
                labels=["junction", disposition],
                attributes={"owner": owner},
            )
        )
    for index in range(enemy_agents):
        visible_entities.append(
            SemanticEntity(
                entity_id=f"enemy-{index}",
                entity_type="agent",
                position=GridPosition(x=index + 1, y=1),
                labels=["agent", "enemy"],
                attributes={"team": "clips", "role": "scrambler"},
            )
        )
    return MettagridState(
        game="cogsguard",
        step=step,
        self_state=SelfState(
            entity_id="agent-0",
            entity_type="agent",
            position=GridPosition(x=0, y=0),
            attributes={"team": "cogs", "agent_id": 0},
            inventory={} if self_inventory is None else self_inventory,
        ),
        visible_entities=visible_entities,
        team_summary=TeamSummary(team_id="cogs", shared_inventory={} if shared_inventory is None else shared_inventory),
        recent_events=[] if recent_events is None else recent_events,
    )


def test_progress_snapshot_renders_metrics_and_milestones() -> None:
    snapshot = ProgressSnapshot(
        objective="resource_coverage",
        summary="coverage active: 2 resources touched; 2 still missing.",
        milestones=["resource types touched: 2"],
        metrics={"resource_types_seen": 2, "progress_stalled": False},
    )

    rendered = snapshot.render(max_metrics=None)

    assert "objective: resource_coverage" in rendered
    assert "summary: coverage active: 2 resources touched; 2 still missing." in rendered
    assert "- resource types touched: 2" in rendered
    assert "- resource_types_seen: 2" in rendered
    assert snapshot.metric("progress_stalled") is False


def test_cogsguard_progress_tracker_marks_resource_coverage_stalls() -> None:
    tracker = CogsguardProgressTracker()

    opening = tracker.snapshot(
        _build_state(
            step=5,
            shared_inventory={"carbon": 4},
            junction_owners=["neutral"],
            enemy_agents=1,
        ),
        objective="resource_coverage",
        seen_resources={"carbon"},
        missing_resources={"oxygen", "germanium", "silicon"},
    )
    stalled = tracker.snapshot(
        _build_state(
            step=24,
            shared_inventory={"carbon": 4},
            junction_owners=["neutral"],
            enemy_agents=1,
        ),
        objective="resource_coverage",
        seen_resources={"carbon"},
        missing_resources={"oxygen", "germanium", "silicon"},
    )

    assert opening.metrics["resource_types_seen"] == 1
    assert opening.metrics["steps_since_resource_progress"] == 0
    assert opening.metrics["progress_stalled"] is False
    assert stalled.metrics["steps_since_resource_progress"] == 19
    assert stalled.metrics["progress_stalled"] is True
    assert "coverage stalled" in stalled.summary


def test_cogsguard_progress_tracker_resets_age_on_objective_switch_and_tracks_pressure() -> None:
    tracker = CogsguardProgressTracker()
    tracker.snapshot(
        _build_state(
            step=3,
            shared_inventory={"carbon": 6},
            junction_owners=["neutral"],
        ),
        objective="resource_coverage",
        seen_resources={"carbon"},
        missing_resources={"oxygen", "germanium", "silicon"},
    )

    bootstrap = tracker.snapshot(
        _build_state(
            step=20,
            shared_inventory={"carbon": 18},
            self_inventory={"heart": 0},
            junction_owners=["neutral"],
        ),
        objective="economy_bootstrap",
        seen_resources={"carbon"},
        missing_resources={"oxygen", "germanium", "silicon"},
    )
    pressure = tracker.snapshot(
        _build_state(
            step=26,
            shared_inventory={"carbon": 18},
            self_inventory={"heart": 1},
            junction_owners=["cogs", "neutral"],
            recent_events=[
                SemanticEvent(
                    event_id="junction_owner_changed:junction-0:26",
                    event_type="junction_owner_changed",
                    step=26,
                    location=GridPosition(x=1, y=0),
                    summary="Junction ownership changed from neutral to cogs.",
                    evidence=["previous_owner=neutral", "current_owner=cogs"],
                )
            ],
        ),
        objective="aligner_pressure",
        seen_resources={"carbon"},
        missing_resources={"oxygen", "germanium", "silicon"},
    )
    stalled_pressure = tracker.snapshot(
        _build_state(
            step=51,
            shared_inventory={"carbon": 18},
            self_inventory={"heart": 1},
            junction_owners=["cogs", "neutral"],
        ),
        objective="aligner_pressure",
        seen_resources={"carbon"},
        missing_resources={"oxygen", "germanium", "silicon"},
    )

    assert bootstrap.metrics["objective_age_steps"] == 0
    assert pressure.metrics["objective_age_steps"] == 0
    assert pressure.metrics["steps_since_map_control_progress"] == 0
    assert pressure.metrics["progress_stalled"] is False
    assert stalled_pressure.metrics["steps_since_map_control_progress"] == 25
    assert stalled_pressure.metrics["progress_stalled"] is True
    assert "pressure stalled" in stalled_pressure.summary


def test_cogsguard_progress_tracker_resets_resource_baseline_on_objective_switch() -> None:
    tracker = CogsguardProgressTracker()
    tracker.snapshot(
        _build_state(
            step=4,
            shared_inventory={"carbon": 40},
        ),
        objective="resource_coverage",
        seen_resources={"carbon"},
        missing_resources={"oxygen", "germanium", "silicon"},
    )

    bootstrap = tracker.snapshot(
        _build_state(
            step=20,
            shared_inventory={"carbon": 10},
            self_inventory={"heart": 0},
        ),
        objective="economy_bootstrap",
        seen_resources={"carbon"},
        missing_resources={"oxygen", "germanium", "silicon"},
    )
    improved = tracker.snapshot(
        _build_state(
            step=21,
            shared_inventory={"carbon": 20},
            self_inventory={"heart": 0},
        ),
        objective="economy_bootstrap",
        seen_resources={"carbon"},
        missing_resources={"oxygen", "germanium", "silicon"},
    )

    assert bootstrap.metrics["objective_age_steps"] == 0
    assert improved.metrics["steps_since_resource_progress"] == 0
    assert "team resource units: 20" in improved.milestones


def test_cogsguard_progress_tracker_counts_carried_resources_toward_economy_progress() -> None:
    tracker = CogsguardProgressTracker()

    tracker.snapshot(
        _build_state(
            step=10,
            shared_inventory={"oxygen": 10},
            self_inventory={"heart": 0},
        ),
        objective="economy_bootstrap",
        seen_resources={"oxygen"},
        missing_resources={"carbon", "germanium", "silicon"},
    )
    carrying = tracker.snapshot(
        _build_state(
            step=11,
            shared_inventory={"oxygen": 10},
            self_inventory={"heart": 0, "oxygen": 40},
        ),
        objective="economy_bootstrap",
        seen_resources={"oxygen"},
        missing_resources={"carbon", "germanium", "silicon"},
    )

    assert carrying.metrics["team_resource_units"] == 50
    assert carrying.metrics["steps_since_resource_progress"] == 0
    assert "team resource units: 50" in carrying.milestones
