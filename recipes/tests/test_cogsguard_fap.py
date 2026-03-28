import inspect

from metta.agent.policies.default_future_attr_pred import DefaultFutureAttrPredConfig
from metta.rl.loss.future_attribute_prediction import FutureAttributePredictionLossConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard_fap


def test_cogsguard_fap_recipe_uses_future_attr_pred_architecture() -> None:
    tool = cogsguard_fap.train()

    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultFutureAttrPredConfig)

    loss_cfg = tool.trainer.losses["future_attr_pred"]
    assert isinstance(loss_cfg, FutureAttributePredictionLossConfig)
    assert loss_cfg.attribute_ids == cogsguard_fap.DEFAULT_FAP.attribute_ids
    assert loss_cfg.prediction_horizon == cogsguard_fap.DEFAULT_FAP.prediction_horizon
    assert loss_cfg.loss_coef == cogsguard_fap.DEFAULT_FAP.loss_coef

    assert all(
        ("future_attr_pred" in slice_cfg.losses) == (slice_cfg.primary_policy == "learner0")
        for slice_cfg in tool.trajectory_isolation.slices
    )


def test_cogsguard_fap_recipe_accepts_loss_overrides() -> None:
    tool = cogsguard_fap.train(
        fap={
            "attribute_ids": [16, 18],
            "prediction_horizon": 2,
            "loss_coef": 0.5,
            "hide_target_tokens_from_policy": True,
        }
    )

    loss_cfg = tool.trainer.losses["future_attr_pred"]
    assert isinstance(loss_cfg, FutureAttributePredictionLossConfig)
    assert loss_cfg.attribute_ids == [16, 18]
    assert loss_cfg.prediction_horizon == 2
    assert loss_cfg.loss_coef == 0.5
    assert loss_cfg.hide_target_tokens_from_policy is True


def test_cogsguard_fap_recipe_keeps_loss_on_student_slice_for_sliced_teacher() -> None:
    tool = cogsguard_fap.train(
        teacher=TeacherConfig(policy_uri="metta://policy/teacher", mode="scripted.eer_cloner.sliced")
    )

    slice_losses = {slice_cfg.name: slice_cfg.losses for slice_cfg in tool.trajectory_isolation.slices}
    assert "future_attr_pred" in slice_losses["ppo"]
    assert all(("future_attr_pred" in losses) == ("ppo_actor" in losses) for losses in slice_losses.values())
    assert tool.scheduler is not None
    assert {gate.loss_instance_name for gate in tool.scheduler.run_gates} == {"teacher_led", "student_led"}


def test_cogsguard_fap_recipe_copies_default_loss_config(monkeypatch) -> None:
    captured: list[FutureAttributePredictionLossConfig] = []

    def fake_train(**kwargs):
        captured.append(kwargs["fap"])
        return kwargs["fap"]

    monkeypatch.setattr(cogsguard_fap.cogsguard_predictive, "train", fake_train)

    first = cogsguard_fap.train()
    first.loss_coef = 123.0
    second = cogsguard_fap.train()

    assert first is captured[0]
    assert second is captured[1]
    assert second is not first
    assert second.loss_coef == cogsguard_fap.DEFAULT_FAP.loss_coef


def test_cogsguard_fap_recipe_exposes_teacher_override() -> None:
    assert "teacher" in inspect.signature(cogsguard_fap.train).parameters
