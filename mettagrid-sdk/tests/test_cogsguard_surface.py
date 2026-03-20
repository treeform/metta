from __future__ import annotations

from mettagrid_sdk.games.cogsguard import CogsguardSemanticSurface
from mettagrid_sdk.games.cogsguard.prompt_adapter import CogsguardPromptAdapter
from mettagrid_sdk.sdk import (
    ActionCatalog,
    ActionDescriptor,
    TeamSummary,
)
from mettagrid_sdk.test_support import LogStub, MemoryStub


def test_cogsguard_semantic_surface_builds_state_and_events(
    cogsguard_case,
) -> None:
    surface = CogsguardSemanticSurface()

    previous_state = surface.build_state(
        cogsguard_case.observation(
            [
                *cogsguard_case.self_agent(
                    inventory={"aligner": 1},
                    features={"agent:group": 0},
                )
            ]
        ),
        policy_env_info=cogsguard_case.policy_env_info,
        step=7,
    )

    current_state = surface.build_state_with_events(
        cogsguard_case.observation(
            [
                *cogsguard_case.self_agent(
                    inventory={"aligner": 1, "heart": 1},
                    features={"agent:group": 0},
                ),
                *cogsguard_case.cell(row_offset=-1, tags=("type:junction",)),
            ]
        ),
        policy_env_info=cogsguard_case.policy_env_info,
        step=8,
        previous_state=previous_state,
    )

    assert current_state.game == "cogsguard"
    assert any(event.event_type == "heart_acquired" for event in current_state.recent_events)
    assert surface.render_state(current_state) == CogsguardPromptAdapter().render_state(current_state)
    assert surface.render_skill_library() == CogsguardPromptAdapter().render_skill_library()


def test_cogsguard_semantic_surface_builds_sdk_with_shared_objectives(
    cogsguard_case,
) -> None:
    surface = CogsguardSemanticSurface()

    state = surface.build_state(
        cogsguard_case.observation([*cogsguard_case.self_agent(features={"agent:group": 0})]),
        policy_env_info=cogsguard_case.policy_env_info,
        step=9,
    ).model_copy(
        update={
            "team_summary": TeamSummary(
                team_id="cogs",
                shared_inventory={"carbon": 3},
                shared_objectives=["existing_objective", "current_objective:resource_coverage"],
            )
        }
    )
    actions = ActionCatalog([ActionDescriptor(name="inspect_shared_surface", description="inspect the sdk state")])

    sdk = surface.build_sdk(
        state,
        actions=actions,
        memory=MemoryStub(records=[]),
        log=LogStub(),
        shared_objectives=["current_objective:resource_coverage", "missing_resource:oxygen"],
    )

    assert sdk.helpers.shared_objectives() == [
        "existing_objective",
        "current_objective:resource_coverage",
        "missing_resource:oxygen",
    ]
    assert sdk.state.team_summary is not None
    assert sdk.state.team_summary.team_id == "cogs"
    assert sdk.state.team_summary.shared_inventory == {"carbon": 3}
    assert [action.name for action in sdk.actions.list_actions()] == ["inspect_shared_surface"]

    sdk_without_team_summary = surface.build_sdk(
        state.model_copy(update={"team_summary": None}),
        actions=ActionCatalog([]),
        memory=MemoryStub(records=[]),
        log=LogStub(),
        shared_objectives=["current_objective:resource_coverage", "missing_resource:oxygen"],
    )

    assert sdk_without_team_summary.state.team_summary is not None
    assert sdk_without_team_summary.state.team_summary.team_id == "cogs"
    assert sdk_without_team_summary.helpers.shared_objectives() == [
        "current_objective:resource_coverage",
        "missing_resource:oxygen",
    ]
