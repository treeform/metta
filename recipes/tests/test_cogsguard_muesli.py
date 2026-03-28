from __future__ import annotations

from types import SimpleNamespace

from metta.rl.loss.muesli import MuesliConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard_muesli


def test_cogsguard_muesli_recipe_adds_loss_with_default_ordering() -> None:
    tool = cogsguard_muesli.train()

    assert tool.trainer.losses.has_loss("muesli")
    cfg = tool.trainer.losses["muesli"]
    assert isinstance(cfg, MuesliConfig)
    assert cfg.use_retrace is True
    assert cfg.prior_forward_minibatch_size == 4096
    assert list(tool.trainer.losses.losses).index("ppo_critic") < list(tool.trainer.losses.losses).index("muesli")
    assert list(tool.trainer.losses.losses).index("muesli") < list(tool.trainer.losses.losses).index("ppo_actor")
    assert tool.stats_reporter.progress_metric == "env_game/cogs/aligned.junction.held"


def test_cogsguard_muesli_recipe_accepts_explicit_config_override() -> None:
    tool = cogsguard_muesli.train(muesli={"use_retrace": False, "prior_forward_minibatch_size": 2048})

    cfg = tool.trainer.losses["muesli"]
    assert isinstance(cfg, MuesliConfig)
    assert cfg.use_retrace is False
    assert cfg.prior_forward_minibatch_size == 2048


def test_cogsguard_muesli_recipe_attaches_loss_to_teacher_slices() -> None:
    tool = cogsguard_muesli.train(
        teacher=TeacherConfig(policy_uri="metta://policy/teacher", mode="scripted.eer_cloner.sliced")
    )

    slice_losses = {slice_cfg.name: slice_cfg.losses for slice_cfg in tool.trajectory_isolation.slices}
    assert "muesli" in slice_losses["ppo"]
    assert tool.scheduler is not None
    assert {gate.loss_instance_name for gate in tool.scheduler.run_gates} == {"teacher_led", "student_led"}


def test_cogsguard_muesli_recipe_forwards_extra_train_kwargs(monkeypatch) -> None:
    captured: dict[str, object] = {}
    sentinel = SimpleNamespace()

    def fake_train(**kwargs: object):
        captured.update(kwargs)
        return sentinel

    monkeypatch.setattr(cogsguard_muesli.cogsguard_predictive, "train", fake_train)

    result = cogsguard_muesli.train(curriculum="curriculum", routed_adapter={"enabled": True})

    assert result is sentinel
    assert captured["mode"] == "muesli"
    assert captured["curriculum"] == "curriculum"
    assert captured["routed_adapter"] == {"enabled": True}
