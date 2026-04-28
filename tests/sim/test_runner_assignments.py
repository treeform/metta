from pathlib import Path

import pytest

import mettagrid.builder.envs as eb
from metta.sim.runner import SimulationRunConfig, run_simulations
from mettagrid.runner.types import EpisodeSpec, PureSingleEpisodeResult


def test_explicit_assignments_are_fixed_across_episodes(monkeypatch: pytest.MonkeyPatch) -> None:
    env = eb.make_navigation(num_agents=2)
    env.game.max_steps = 1

    assignments = [0, 1]
    simulation = SimulationRunConfig(
        env=env,
        num_episodes=2,
        assignments=assignments,
        # Even if set, explicit assignments should stay fixed.
        shuffle_assignments=True,
    )
    assert simulation.shuffle_assignments is False

    captured_assignments: list[list[int]] = []

    def fake_run_episode_isolated(
        spec: EpisodeSpec,
        results_path: Path,
        replay_path: Path | None = None,
    ) -> PureSingleEpisodeResult:
        _ = (results_path, replay_path)
        captured_assignments.append(list(spec.assignments))
        return PureSingleEpisodeResult(
            rewards=[0.0, 0.0],
            action_timeouts=[0, 0],
            stats={"game": {}, "agent": [{}, {}]},
            steps=1,
        )

    monkeypatch.setattr("metta.sim.runner.run_episode_isolated", fake_run_episode_isolated)

    results = run_simulations(
        policy_uris=["mock://noop", "mock://random"],
        simulations=[simulation],
        replay_dir=None,
        seed=42,
        max_workers=1,
    )

    episodes = results[0].results.episodes
    assert len(episodes) == 2
    assert captured_assignments == [assignments, assignments]
    for episode in episodes:
        assert episode.assignments == assignments
