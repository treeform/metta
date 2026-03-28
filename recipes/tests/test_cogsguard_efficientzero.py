import inspect

from metta.agent.policies.default_future_latent import DefaultFutureLatentConfig
from metta.rl.loss.future_latent_ema import FutureLatentEMALossConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard_efficientzero


def test_cogsguard_efficientzero_recipe_enables_consistency_loss() -> None:
    tool = cogsguard_efficientzero.train()

    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultFutureLatentConfig)
    assert architecture.future_latent_hidden == cogsguard_efficientzero.DEFAULT_EFFICIENTZERO_CONSISTENCY_HIDDEN

    loss_cfg = tool.trainer.losses["future_latent_ema"]
    assert isinstance(loss_cfg, FutureLatentEMALossConfig)
    assert loss_cfg.loss_coef == cogsguard_efficientzero.DEFAULT_EFFICIENTZERO_CONSISTENCY_COEF
    assert loss_cfg.ema_decay == cogsguard_efficientzero.DEFAULT_EFFICIENTZERO_CONSISTENCY_DECAY
    assert loss_cfg.prediction_horizon == cogsguard_efficientzero.DEFAULT_EFFICIENTZERO_CONSISTENCY_HORIZON
    assert all(
        ("future_latent_ema" in slice_cfg.losses) == (slice_cfg.primary_policy == "learner0")
        for slice_cfg in tool.trajectory_isolation.slices
    )


def test_cogsguard_efficientzero_recipe_accepts_consistency_overrides() -> None:
    tool = cogsguard_efficientzero.train(
        efficientzero_consistency_coef=0.2,
        efficientzero_consistency_decay=0.8,
        efficientzero_consistency_horizon=3,
        efficientzero_consistency_hidden=96,
    )

    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultFutureLatentConfig)
    assert architecture.future_latent_hidden == 96

    loss_cfg = tool.trainer.losses["future_latent_ema"]
    assert isinstance(loss_cfg, FutureLatentEMALossConfig)
    assert loss_cfg.loss_coef == 0.2
    assert loss_cfg.ema_decay == 0.8
    assert loss_cfg.prediction_horizon == 3


def test_cogsguard_efficientzero_recipe_keeps_loss_on_student_slice_for_sliced_teacher() -> None:
    tool = cogsguard_efficientzero.train(
        teacher=TeacherConfig(policy_uri="metta://policy/teacher", mode="scripted.eer_cloner.sliced")
    )

    slice_losses = {slice_cfg.name: slice_cfg.losses for slice_cfg in tool.trajectory_isolation.slices}
    assert "future_latent_ema" in slice_losses["ppo"]
    assert all(("future_latent_ema" in losses) == ("ppo_critic" in losses) for losses in slice_losses.values())
    assert tool.scheduler is not None
    assert {gate.loss_instance_name for gate in tool.scheduler.run_gates} == {"teacher_led", "student_led"}


def test_cogsguard_efficientzero_recipe_exposes_teacher_override() -> None:
    assert "teacher" in inspect.signature(cogsguard_efficientzero.train).parameters
