import inspect

from metta.rl.loss.vic_rec_core import VICRecCoreLossConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard_vic_rec_core


def test_cogsguard_vic_rec_core_recipe_enables_aux_loss() -> None:
    tool = cogsguard_vic_rec_core.train()

    loss_cfg = tool.trainer.losses["vic_rec_core"]
    assert isinstance(loss_cfg, VICRecCoreLossConfig)
    assert loss_cfg.unroll_steps == cogsguard_vic_rec_core.DEFAULT_VIC_REC_CORE.unroll_steps
    assert loss_cfg.loss_coef == cogsguard_vic_rec_core.DEFAULT_VIC_REC_CORE.loss_coef

    ordered_losses = list(tool.trainer.losses.losses)
    assert ordered_losses.index("ppo_critic") < ordered_losses.index("vic_rec_core") < ordered_losses.index("ppo_actor")
    assert all(
        ("vic_rec_core" in slice_cfg.losses) == (slice_cfg.primary_policy == "learner0")
        for slice_cfg in tool.trajectory_isolation.slices
    )


def test_cogsguard_vic_rec_core_recipe_accepts_loss_overrides() -> None:
    tool = cogsguard_vic_rec_core.train(
        vic_rec_core={
            "unroll_steps": 3,
            "lstm_width": 32,
            "loss_coef": 0.01,
        }
    )

    loss_cfg = tool.trainer.losses["vic_rec_core"]
    assert isinstance(loss_cfg, VICRecCoreLossConfig)
    assert loss_cfg.unroll_steps == 3
    assert loss_cfg.lstm_width == 32
    assert loss_cfg.loss_coef == 0.01


def test_cogsguard_vic_rec_core_recipe_keeps_loss_on_student_slice_for_sliced_teacher() -> None:
    tool = cogsguard_vic_rec_core.train(
        teacher=TeacherConfig(policy_uri="metta://policy/teacher", mode="scripted.eer_cloner.sliced")
    )

    slice_losses = {slice_cfg.name: slice_cfg.losses for slice_cfg in tool.trajectory_isolation.slices}
    assert "vic_rec_core" in slice_losses["ppo"]
    assert all(("vic_rec_core" in losses) == ("ppo_critic" in losses) for losses in slice_losses.values())
    assert tool.scheduler is not None
    assert {gate.loss_instance_name for gate in tool.scheduler.run_gates} == {"teacher_led", "student_led"}


def test_cogsguard_vic_rec_core_recipe_exposes_teacher_override() -> None:
    assert "teacher" in inspect.signature(cogsguard_vic_rec_core.train).parameters
