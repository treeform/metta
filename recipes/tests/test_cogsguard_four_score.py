from __future__ import annotations

from recipes.experiment import cogsguard_four_score


def test_make_env_has_four_teams_and_32_agents() -> None:
    env = cogsguard_four_score.make_env()

    assert env.game.num_agents == 32
    assert env.game.obs.num_tokens == 400
    assert sorted(tag for tag in env.game.tags if tag.startswith("team:")) == [
        "team:cogs_blue",
        "team:cogs_green",
        "team:cogs_red",
        "team:cogs_yellow",
    ]


def test_train_defaults_to_large_forward_pass_target() -> None:
    tool = cogsguard_four_score.train()

    assert tool.training_env.forward_pass_minibatch_target_size == 32768
    assert tool.trainer.minibatch_size == 131072
