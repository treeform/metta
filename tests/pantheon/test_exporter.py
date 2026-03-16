from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from cog_cognition.analysis.trajectory import (
    AgentMotifSummary,
    ResourceVector,
    RoleCounts,
    RoleDistanceSummary,
    TrajectoryCheckpoint,
    TrajectoryMilestones,
    TrajectoryReport,
)

from mettagrid.policy.policy import PolicySpec
from pantheon.exporter import build_pantheon_bundle, main, write_pantheon_bundle
from vibeservatory.backend.dashboard_backend.pantheon.router import PantheonStory as RouterPantheonStory


def _identity_token(policy_identity: str) -> str:
    return hashlib.sha1(policy_identity.encode("utf-8")).hexdigest()[:10]


def _checkpoint(**overrides: object) -> TrajectoryCheckpoint:
    payload = {
        "step": 1000,
        "avg_reward_per_agent": 4.0,
        "aligned_junctions": 10,
        "aligned_junctions_gained": 12,
        "aligned_junction_held": 20_000.0,
        "enemy_aligned_junction_held": 12_000.0,
        "control_per_heart_withdrawn": 500.0,
        "effective_heart_gains": 16,
        "effective_heart_spends": 12,
        "affordable_hearts_in_bank": 2,
        "control_per_heart_gain": 320.0,
        "control_per_heart_spend": 450.0,
        "control_per_alignment_gain": 600.0,
        "team_inventory": ResourceVector(carbon=60, oxygen=60, germanium=60, silicon=60),
        "team_deposits": ResourceVector(carbon=120, oxygen=120, germanium=120, silicon=120),
        "team_withdrawals": ResourceVector(heart=3),
        "equipped_roles": RoleCounts(miner=3, aligner=4, scrambler=1),
        "declared_roles": RoleCounts(miner=3, aligner=4, scrambler=1),
        "role_max_hub_distance": RoleDistanceSummary(miner=14, aligner=24, scrambler=38),
        "carrying_hearts": 1,
        "carrying_resources": 6,
        "stationary_agents": 1,
        "max_stationary_streak": 4,
        "far_enemy_junctions_seen": 2,
        "far_neutral_junctions_seen": 3,
        "frontier_neutral_junctions": 2,
        "best_frontier_coverage": 4,
        "best_enemy_scramble_block": 1,
        "heart_supply_capacity": 2,
        "pressure_budget": 3,
        "pressure_oversubscription": 0,
        "aligner_target_collisions": 0,
        "unique_aligner_targets": 4,
        "hub_zone_agents": 2,
        "hub_queue_agents": 1,
        "low_hp_agents": 0,
        "risky_low_hp_agents": 0,
        "payload_risk_agents": 0,
        "gearless_unaffordable_agents": 0,
        "heart_starved_agents": 0,
        "cumulative_low_hp_steps": 0,
        "cumulative_risky_low_hp_steps": 0,
        "cumulative_payload_risk_steps": 0,
    }
    payload.update(overrides)
    return TrajectoryCheckpoint(**payload)


def _report(
    *,
    policy_name: str,
    policy_identity: str | None = None,
    seed: int,
    avg_reward_per_agent: float,
    final_aligned_junction_held: float,
    final_enemy_aligned_junction_held: float,
    insights: list[str],
) -> TrajectoryReport:
    return TrajectoryReport(
        policy_name=policy_name,
        policy_identity=policy_identity or policy_name,
        mission_name="machina_1",
        seed=seed,
        steps=1000,
        avg_reward_per_agent=avg_reward_per_agent,
        avg_deaths_per_agent=0.25,
        final_aligned_junctions=10,
        final_aligned_junction_held=final_aligned_junction_held,
        final_enemy_aligned_junction_held=final_enemy_aligned_junction_held,
        plateau_step=840,
        checkpoints=[
            _checkpoint(step=250, aligned_junction_held=4_000.0, enemy_aligned_junction_held=6_000.0),
            _checkpoint(
                step=1000,
                avg_reward_per_agent=avg_reward_per_agent,
                aligned_junction_held=final_aligned_junction_held,
                enemy_aligned_junction_held=final_enemy_aligned_junction_held,
            ),
        ],
        milestones=TrajectoryMilestones(
            first_miner_gear_step=14,
            first_aligner_gear_step=28,
            first_heart_withdrawal_step=96,
            first_alignment_step=144,
            first_scramble_step=512,
        ),
        agent_motifs=[
            AgentMotifSummary(
                agent_id=2,
                declared_role="aligner",
                target_switches=3,
                target_abandonments=1,
                target_progress_steps=12,
                target_regress_steps=2,
                target_stall_steps=1,
                max_hearts_carried=1,
            )
        ],
        insights=insights,
    )


def test_build_pantheon_bundle_exports_structured_trajectory_stories() -> None:
    bundle = build_pantheon_bundle(
        [
            _report(
                policy_name="GlankyPolicy",
                seed=7,
                avg_reward_per_agent=5.5,
                final_aligned_junction_held=24_000.0,
                final_enemy_aligned_junction_held=12_000.0,
                insights=[
                    "Trajectory looks coherent: economy converts into hearts and control "
                    "without an obvious phase-shape failure."
                ],
            ),
            _report(
                policy_name="CrankyPolicy",
                seed=9,
                avg_reward_per_agent=-1.0,
                final_aligned_junction_held=9_000.0,
                final_enemy_aligned_junction_held=22_000.0,
                insights=[
                    "The late game is stagnating: banked resources continue rising while held control grows too slowly."
                ],
            ),
        ],
        generated_at="2026-03-15T00:00:00Z",
    )

    assert bundle.title == "Pantheon Trajectory Bank"
    assert len(bundle.stories) == 2

    fame_story = next(story for story in bundle.stories if story.policy == "GlankyPolicy")
    lame_story = next(story for story in bundle.stories if story.policy == "CrankyPolicy")

    assert fame_story.hall == "fame"
    assert fame_story.title == "Coherent Control Loop"
    assert fame_story.source == "trajectory_analysis"
    assert fame_story.trajectory is not None
    assert fame_story.trajectory.map_name == "machina_1"
    assert fame_story.trajectory.role == "aligner"
    assert fame_story.trajectory.outcome == "fame"
    assert fame_story.beats[0].label == "First miner gear"
    assert any(item.label == "Outcome" for item in fame_story.evidence)
    assert "control conversion" in fame_story.learning_targets

    assert lame_story.hall == "lame"
    assert lame_story.title == "Resource Bank Stall"
    assert "economy conversion" in lame_story.learning_targets


def test_build_pantheon_bundle_matches_pantheon_router_contract() -> None:
    bundle = build_pantheon_bundle(
        [
            _report(
                policy_name="GlankyPolicy",
                policy_identity='{"class_path":"fake.glanky.Policy","data_path":null,"init_kwargs":{}}',
                seed=7,
                avg_reward_per_agent=5.5,
                final_aligned_junction_held=24_000.0,
                final_enemy_aligned_junction_held=12_000.0,
                insights=[
                    "Trajectory looks coherent: economy converts into hearts and control "
                    "without an obvious phase-shape failure."
                ],
            )
        ],
        generated_at="2026-03-15T00:00:00Z",
    )

    story_payload = bundle.stories[0].model_dump(mode="json")
    validated = RouterPantheonStory.model_validate(story_payload)

    assert validated.model_dump(mode="json") == story_payload


def test_write_pantheon_bundle_writes_and_merges_by_story_id(tmp_path: Path) -> None:
    original = build_pantheon_bundle(
        [
            _report(
                policy_name="MergePolicy",
                seed=5,
                avg_reward_per_agent=1.0,
                final_aligned_junction_held=14_000.0,
                final_enemy_aligned_junction_held=13_000.0,
                insights=[
                    "Trajectory looks coherent: economy converts into hearts and control "
                    "without an obvious phase-shape failure."
                ],
            )
        ],
        generated_at="2026-03-15T00:00:00Z",
    )
    write_pantheon_bundle(original, tmp_path)

    updated_story = original.stories[0].model_copy(update={"title": "Updated Motif Title"})
    updated = original.model_copy(update={"stories": [updated_story]})
    write_pantheon_bundle(updated, tmp_path, merge_existing=True)

    payload = json.loads((tmp_path / "stories.json").read_text(encoding="utf-8"))
    assert payload["title"] == "Pantheon Trajectory Bank"
    assert len(payload["stories"]) == 1
    assert payload["stories"][0]["title"] == "Updated Motif Title"


def test_write_pantheon_bundle_keeps_distinct_policies_with_shared_display_names(tmp_path: Path) -> None:
    alpha_identity = '{"class_path":"fake.alpha.Policy","data_path":null,"init_kwargs":{}}'
    beta_identity = '{"class_path":"fake.beta.Policy","data_path":null,"init_kwargs":{}}'
    alpha_bundle = build_pantheon_bundle(
        [
            _report(
                policy_name="Policy",
                policy_identity=alpha_identity,
                seed=42,
                avg_reward_per_agent=3.0,
                final_aligned_junction_held=18_000.0,
                final_enemy_aligned_junction_held=11_000.0,
                insights=[
                    "Trajectory looks coherent: economy converts into hearts and control "
                    "without an obvious phase-shape failure."
                ],
            )
        ],
        generated_at="2026-03-15T00:00:00Z",
    )
    beta_bundle = build_pantheon_bundle(
        [
            _report(
                policy_name="Policy",
                policy_identity=beta_identity,
                seed=42,
                avg_reward_per_agent=1.5,
                final_aligned_junction_held=15_000.0,
                final_enemy_aligned_junction_held=13_000.0,
                insights=[
                    "Trajectory looks coherent: economy converts into hearts and control "
                    "without an obvious phase-shape failure."
                ],
            )
        ],
        generated_at="2026-03-15T00:00:00Z",
    )

    write_pantheon_bundle(alpha_bundle, tmp_path)
    write_pantheon_bundle(beta_bundle, tmp_path, merge_existing=True)

    payload = json.loads((tmp_path / "stories.json").read_text(encoding="utf-8"))

    assert len(payload["stories"]) == 2
    assert {story["story_id"] for story in payload["stories"]} == {
        f"policy-{_identity_token(alpha_identity)}-machina-1-42",
        f"policy-{_identity_token(beta_identity)}-machina-1-42",
    }
    assert {story["run_id"] for story in payload["stories"]} == {
        f"policy-{_identity_token(alpha_identity)}-machina_1-seed-42",
        f"policy-{_identity_token(beta_identity)}-machina_1-seed-42",
    }


def test_build_pantheon_bundle_classifies_tied_zero_control_as_same() -> None:
    bundle = build_pantheon_bundle(
        [
            _report(
                policy_name="TinyRunPolicy",
                seed=3,
                avg_reward_per_agent=0.0,
                final_aligned_junction_held=0.0,
                final_enemy_aligned_junction_held=0.0,
                insights=[
                    "Opening pressure is overcommitted to aligners before the economy is online; "
                    "early deposits are too low for the role mix."
                ],
            )
        ],
        generated_at="2026-03-15T00:00:00Z",
    )

    assert bundle.stories[0].hall == "same"


def test_pantheon_export_main_writes_bundle(tmp_path: Path, monkeypatch) -> None:
    class _ParsedPolicy:
        def __init__(self, class_path: str) -> None:
            self._class_path = class_path

        def to_policy_spec(self) -> PolicySpec:
            return PolicySpec(class_path=self._class_path)

    monkeypatch.setattr(
        "pantheon.exporter.parse_policy_spec",
        lambda raw: _ParsedPolicy(f"fake.{raw}.Policy"),
    )
    monkeypatch.setattr(
        "pantheon.exporter.analyze_cogsguard_policy",
        lambda **kwargs: _report(
            policy_name=kwargs["policy_spec"].name,
            policy_identity=kwargs["policy_spec"].class_path,
            seed=kwargs["seed"],
            avg_reward_per_agent=3.0,
            final_aligned_junction_held=18_000.0,
            final_enemy_aligned_junction_held=11_000.0,
            insights=[
                "Trajectory looks coherent: economy converts into hearts and control "
                "without an obvious phase-shape failure."
            ],
        ),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pantheon-export",
            "--policy",
            "alpha",
            "--policy",
            "beta",
            "--output-root",
            str(tmp_path),
            "--generated-at",
            "2026-03-15T00:00:00Z",
        ],
    )

    main()

    payload = json.loads((tmp_path / "stories.json").read_text(encoding="utf-8"))
    assert [story["policy"] for story in payload["stories"]] == ["Policy", "Policy"]
    assert {story["story_id"] for story in payload["stories"]} == {
        f"policy-{_identity_token('fake.alpha.Policy')}-machina-1-42",
        f"policy-{_identity_token('fake.beta.Policy')}-machina-1-42",
    }
