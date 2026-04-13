from __future__ import annotations

from types import SimpleNamespace

from cogames.games.cogs_vs_clips.game.teams.four_score import FourScoreVariant
from cogames.games.cogs_vs_clips.game.teams.team import TeamVariant
from mettagrid.config.obs_config import ObsConfig
from recipes.experiment import cogsguard_four_score


def test_make_env_has_four_teams_and_32_agents() -> None:
    env = cogsguard_four_score.make_env()

    assert env.game.num_agents == 32
    assert env.game.obs.num_tokens == ObsConfig().num_tokens == 500
    assert sorted(tag for tag in env.game.tags if tag.startswith("team:")) == [
        "team:cogs_blue",
        "team:cogs_green",
        "team:cogs_red",
        "team:cogs_yellow",
    ]


def test_make_env_respects_num_teams_override() -> None:
    env = cogsguard_four_score.make_env(cogs_per_team=1, num_teams=2)

    assert env.game.num_agents == 2
    assert sorted(tag for tag in env.game.tags if tag.startswith("team:")) == [
        "team:cogs_blue",
        "team:cogs_red",
    ]


def test_train_defaults_to_large_forward_pass_target() -> None:
    tool = cogsguard_four_score.train()

    assert tool.training_env.forward_pass_minibatch_target_size == 32768
    assert tool.trainer.minibatch_size == 131072
    assert cogsguard_four_score.FOUR_SCORE_HELD_AVG_METRIC in tool.training_env.step_info_keys
    assert cogsguard_four_score.FOUR_SCORE_HELD_AVG_METRIC in tool.stats_reporter.default_zero_metrics
    assert "env_game/cogs/aligned.junction.held" not in tool.training_env.step_info_keys
    assert "env_game/clips/aligned.junction.held" not in tool.training_env.step_info_keys
    assert tool.training_env.step_info_keys[-5:] == (
        "env_game/cogs_red/aligned.junction.held",
        "env_game/cogs_blue/aligned.junction.held",
        "env_game/cogs_green/aligned.junction.held",
        "env_game/cogs_yellow/aligned.junction.held",
        cogsguard_four_score.FOUR_SCORE_HELD_AVG_METRIC,
    )
    assert tool.stats_reporter.default_zero_metrics == (
        "env_game/cogs_red/aligned.junction.held",
        "env_game/cogs_blue/aligned.junction.held",
        "env_game/cogs_green/aligned.junction.held",
        "env_game/cogs_yellow/aligned.junction.held",
        cogsguard_four_score.FOUR_SCORE_HELD_AVG_METRIC,
    )
    assert tool.stats_reporter.progress_metric == cogsguard_four_score.FOUR_SCORE_HELD_AVG_METRIC
    assert tool.stats_reporter.progress_metric_label == "held_avg"


def test_train_respects_num_teams_override_for_metrics() -> None:
    tool = cogsguard_four_score.train(cogs_per_team=1, num_teams=2)

    assert tool.training_env.step_info_keys[-3:] == (
        "env_game/cogs_red/aligned.junction.held",
        "env_game/cogs_blue/aligned.junction.held",
        cogsguard_four_score.FOUR_SCORE_HELD_AVG_METRIC,
    )
    assert tool.stats_reporter.default_zero_metrics == (
        "env_game/cogs_red/aligned.junction.held",
        "env_game/cogs_blue/aligned.junction.held",
        cogsguard_four_score.FOUR_SCORE_HELD_AVG_METRIC,
    )
    assert tool.evaluator.simulations[0].env.game.num_agents == 2


def test_four_score_variant_skips_aggregate_held_handler_without_agents() -> None:
    variant = FourScoreVariant(num_teams=1)
    env = SimpleNamespace(game=SimpleNamespace(agents=[], on_tick=None))
    mission = SimpleNamespace(required_variant=lambda cls: TeamVariant(team_sizes={"cogs_red": 1}))

    variant.modify_env(mission, env)

    assert env.game.on_tick is None
