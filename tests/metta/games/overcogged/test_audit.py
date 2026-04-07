"""Audit output and instrumentation tests for Overcogged."""

import json

from metta.games.games import GAMES
from metta.games.overcogged import audit


def test_run_audit_detailed_returns_episode_summaries() -> None:
    info = GAMES["overcogged"]
    summary, episodes = audit.run_audit_detailed(
        policy_uri=info["policy_uri"],
        variants=[],
        episodes=2,
        max_steps=120,
        num_agents=1,
        seed=7,
    )
    assert summary.episodes == 2
    assert len(episodes) == 2
    assert episodes[0].steps == 120


def test_episode_jsonl_writer_emits_one_record_per_episode(tmp_path) -> None:
    episodes = [
        audit.EpisodeSummary(
            reward_sum=1.0,
            steps=10,
            elapsed_s=0.1,
            orders_arrived=2.0,
            orders_arrived_salad=1.0,
            orders_arrived_soup=1.0,
            orders_arrived_fries=0.0,
            orders_served=1.0,
            orders_served_salad=1.0,
            orders_served_soup=0.0,
            orders_served_fries=0.0,
            orders_expired=0.0,
            orders_expired_salad=0.0,
            orders_expired_soup=0.0,
            orders_expired_fries=0.0,
            soups_ready=1.0,
            soups_burned=0.0,
            soups_started=1.0,
            pots_cleared=0.0,
            fries_ready=0.0,
            fries_burned=0.0,
            fries_started=0.0,
            fryers_cleared=0.0,
            plates_washed=1.0,
            queue_samples=10.0,
            queue_salad_depth_sum=4.0,
            queue_soup_depth_sum=3.0,
            queue_fries_depth_sum=1.0,
            orders_active_sum=8.0,
        ),
        audit.EpisodeSummary(
            reward_sum=2.0,
            steps=10,
            elapsed_s=0.1,
            orders_arrived=2.0,
            orders_arrived_salad=1.0,
            orders_arrived_soup=1.0,
            orders_arrived_fries=0.0,
            orders_served=2.0,
            orders_served_salad=1.0,
            orders_served_soup=1.0,
            orders_served_fries=0.0,
            orders_expired=0.0,
            orders_expired_salad=0.0,
            orders_expired_soup=0.0,
            orders_expired_fries=0.0,
            soups_ready=0.0,
            soups_burned=0.0,
            soups_started=1.0,
            pots_cleared=0.0,
            fries_ready=1.0,
            fries_burned=0.0,
            fries_started=1.0,
            fryers_cleared=0.0,
            plates_washed=1.0,
            queue_samples=10.0,
            queue_salad_depth_sum=3.0,
            queue_soup_depth_sum=2.0,
            queue_fries_depth_sum=1.0,
            orders_active_sum=7.0,
        ),
    ]
    path = tmp_path / "episodes.jsonl"
    audit._write_episode_jsonl(str(path), episodes)
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["steps"] == 10
    assert first["orders_served"] == 1.0


def test_profile_runs_reports_expected_percentiles() -> None:
    runs = [
        audit.EpisodeSummary(
            reward_sum=1.0,
            steps=100,
            elapsed_s=0.10,
            orders_arrived=3.0,
            orders_arrived_salad=1.0,
            orders_arrived_soup=1.0,
            orders_arrived_fries=1.0,
            orders_served=2.0,
            orders_served_salad=1.0,
            orders_served_soup=1.0,
            orders_served_fries=0.0,
            orders_expired=1.0,
            orders_expired_salad=0.0,
            orders_expired_soup=0.0,
            orders_expired_fries=1.0,
            soups_ready=1.0,
            soups_burned=0.0,
            soups_started=1.0,
            pots_cleared=0.0,
            fries_ready=1.0,
            fries_burned=0.0,
            fries_started=1.0,
            fryers_cleared=0.0,
            plates_washed=1.0,
            queue_samples=10.0,
            queue_salad_depth_sum=3.0,
            queue_soup_depth_sum=3.0,
            queue_fries_depth_sum=4.0,
            orders_active_sum=7.0,
        ),
        audit.EpisodeSummary(
            reward_sum=2.0,
            steps=100,
            elapsed_s=0.20,
            orders_arrived=3.0,
            orders_arrived_salad=1.0,
            orders_arrived_soup=1.0,
            orders_arrived_fries=1.0,
            orders_served=3.0,
            orders_served_salad=1.0,
            orders_served_soup=1.0,
            orders_served_fries=1.0,
            orders_expired=0.0,
            orders_expired_salad=0.0,
            orders_expired_soup=0.0,
            orders_expired_fries=0.0,
            soups_ready=1.0,
            soups_burned=0.0,
            soups_started=1.0,
            pots_cleared=0.0,
            fries_ready=1.0,
            fries_burned=0.0,
            fries_started=1.0,
            fryers_cleared=0.0,
            plates_washed=1.0,
            queue_samples=10.0,
            queue_salad_depth_sum=2.0,
            queue_soup_depth_sum=3.0,
            queue_fries_depth_sum=5.0,
            orders_active_sum=6.0,
        ),
    ]
    profile = audit._profile_runs(runs)
    assert profile.episodes_per_s > 6.0
    assert profile.elapsed_s_min == 0.10
    assert profile.elapsed_s_max == 0.20
    assert profile.steps_per_s_min == 500.0


def test_mechanics_coverage_full_profile_detects_missing_fries_serves() -> None:
    runs = [
        audit.EpisodeSummary(
            reward_sum=2.0,
            steps=120,
            elapsed_s=0.10,
            orders_arrived=4.0,
            orders_arrived_salad=2.0,
            orders_arrived_soup=1.0,
            orders_arrived_fries=1.0,
            orders_served=3.0,
            orders_served_salad=2.0,
            orders_served_soup=1.0,
            orders_served_fries=0.0,
            orders_expired=1.0,
            orders_expired_salad=0.0,
            orders_expired_soup=0.0,
            orders_expired_fries=1.0,
            soups_ready=1.0,
            soups_burned=0.0,
            soups_started=1.0,
            pots_cleared=0.0,
            fries_ready=0.0,
            fries_burned=0.0,
            fries_started=1.0,
            fryers_cleared=0.0,
            plates_washed=1.0,
            queue_samples=10.0,
            queue_salad_depth_sum=2.0,
            queue_soup_depth_sum=2.0,
            queue_fries_depth_sum=2.0,
            orders_active_sum=6.0,
        ),
    ]
    coverage = audit._compute_mechanics_coverage(
        runs=runs,
        max_steps=120,
        profile_name="full",
        min_completion_rate=1.0,
        min_score=1.0,
    )
    assert coverage.passed is False
    assert "served_fries" in coverage.failures
    assert "fries_path_touched" not in coverage.failures


def test_print_summary_emits_mechanics_totals(capsys) -> None:
    summary = audit.AggregateSummary(
        policy_uri="metta://policy/overcogged_agent",
        variants=(),
        episodes=3,
        avg_reward_sum=3.0,
        avg_steps=120.0,
        avg_elapsed_s=0.1,
        avg_steps_per_s=1200.0,
        avg_orders_arrived=4.0,
        avg_orders_served=3.0,
        avg_orders_expired=1.0,
        avg_soups_ready=1.0,
        avg_soups_burned=0.0,
        avg_fries_ready=1.0,
        avg_fries_burned=0.0,
        avg_pending_orders=2.0,
        avg_queue_salad_depth=1.0,
        avg_queue_soup_depth=1.0,
        avg_queue_fries_depth=0.5,
    )
    mechanics = audit.MechanicsCoverage(
        profile_name="core",
        completion_rate=1.0,
        total_orders_served=6.0,
        total_orders_served_salad=2.0,
        total_orders_served_soup=3.0,
        total_orders_served_fries=1.0,
        total_soups_started=3.0,
        total_fries_started=2.0,
        total_plates_washed=4.0,
        total_queue_samples=90.0,
        total_action_timeouts=0.0,
        recipe_types_served=3,
        fries_path_touched=True,
        checks_total=6,
        checks_passed=6,
        score=1.0,
        failures=(),
        passed=True,
    )

    audit._print_summary(summary, mechanics=mechanics)
    output = capsys.readouterr().out
    assert "total_orders_served=6.0" in output
    assert "total_orders_served_salad=2.0" in output
    assert "total_orders_served_soup=3.0" in output
    assert "total_orders_served_fries=1.0" in output
    assert "total_soups_started=3.0" in output
    assert "total_fries_started=2.0" in output
    assert "total_plates_washed=4.0" in output
    assert "total_action_timeouts=0.0" in output


def test_build_agent_behavior_summary_reads_task_timeline_from_replay() -> None:
    replay_data = {
        "max_steps": 5,
        "action_names": ["noop", "move_east", "put_items"],
        "objects": [
            {
                "agent_id": 0,
                "policy_infos": [
                    [0, {"policy_name": "overcogged_agent", "role": "prep", "current_task": "check orders"}],
                    [1, {"policy_name": "overcogged_agent", "role": "prep", "current_task": "fetch veg"}],
                    [3, {"policy_name": "overcogged_agent", "role": "prep", "current_task": "chop veg"}],
                ],
                "action_id": [[0, 0], [1, 1], [4, 2]],
            }
        ],
    }

    summary = audit._build_agent_behavior_summary(
        replay_data=replay_data,
        agent_id=0,
        reward_sum=1.25,
        agent_stats={
            "orders_served": 1,
            "orders_served_salad": 1,
            "soups_started": 0,
            "fries_started": 0,
            "plates_washed": 0,
        },
    )

    assert summary.role == "prep"
    assert summary.policy_name == "overcogged_agent"
    assert summary.top_tasks[0].label == "fetch veg"
    assert summary.top_tasks[0].count == 2
    assert summary.task_segments[0].task == "check orders"
    assert summary.task_segments[0].steps == 1
    assert summary.task_segments[1].task == "fetch veg"
    assert summary.task_segments[1].steps == 2
    assert summary.task_segments[2].task == "chop veg"
    assert summary.task_segments[2].steps == 2
    assert summary.top_actions[0].label == "move_east"
