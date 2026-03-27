from recipes.experiment import cogsguard_rlexplore_rnd


def test_cogsguard_rlexplore_rnd_wires_loss() -> None:
    tool = cogsguard_rlexplore_rnd.train()

    assert "rlexplore_rnd" in tool.trainer.losses.losses
    loss_cfg = tool.trainer.losses["rlexplore_rnd"]
    assert loss_cfg.embedding_key == "core"
    assert loss_cfg.reward_scale > 0.0
