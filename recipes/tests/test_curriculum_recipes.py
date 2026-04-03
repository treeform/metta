from __future__ import annotations

from recipes.experiment import curriculum, curriculum_miner


def test_learning_progress_curriculum_recipe_builds() -> None:
    cfg = curriculum.make_curriculum(
        num_agents=4,
        max_steps=100,
        include_eval_missions=False,
        include_fixed_maps=False,
    )

    assert cfg.task_generator is not None


def test_curriculum_miner_env_builds() -> None:
    env = curriculum_miner.mettagrid(num_agents=4, max_steps=100)

    assert env.game.num_agents == 4
    assert env.game.max_steps == 100
    assert env.game.actions.change_vibe.enabled is False
