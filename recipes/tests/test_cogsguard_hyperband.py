from metta.sweep.parameter_config import CategoricalParameterConfig
from recipes.experiment import cogsguard, cogsguard_hyperband


def test_hyperband_reuses_base_sweep_search_space() -> None:
    base = cogsguard.sweep("cogsguard.base")
    tool = cogsguard_hyperband.hyperband("cogsguard.hyperband")

    assert tool.search_space == base.search_space
    assert tool.protein_metric == "env_collective/cogs/aligned.junction.held"
    assert tool.recipe_module == "recipes.experiment.cogsguard_hyperband"
    assert tool.train_entrypoint == "train_sweep"
    assert tool.eval_entrypoint == "evaluate_stub"


def test_hyperband_can_search_across_variant_sets() -> None:
    tool = cogsguard_hyperband.hyperband(
        "cogsguard.hyperband.test",
        search_variant_sets=[
            ["milestones", "credit", "penalize_vibe_change"],
            ["no_clips", "aligner", "miner", "scrambler"],
            ["no_clips", "milestones_2"],
        ],
    )
    space = tool.search_space

    assert isinstance(space["variants"], CategoricalParameterConfig)
    assert space["variants"].choices == [
        '["milestones","credit","penalize_vibe_change"]',
        '["no_clips","aligner","miner","scrambler"]',
        '["no_clips","milestones_2"]',
    ]
    assert space["trainer.total_timesteps"] == 3_000_000_000
