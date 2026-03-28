import inspect

from metta.rl.loss.ada_world import AdaWorldLossConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard_ada_world


def test_cogsguard_ada_world_recipe_enables_aux_loss() -> None:
    tool = cogsguard_ada_world.train()

    loss_cfg = tool.trainer.losses["ada_world"]
    assert isinstance(loss_cfg, AdaWorldLossConfig)
    assert loss_cfg.unroll_steps == cogsguard_ada_world.DEFAULT_ADA_WORLD.unroll_steps
    assert loss_cfg.loss_coef == cogsguard_ada_world.DEFAULT_ADA_WORLD.loss_coef

    ordered_losses = list(tool.trainer.losses.losses)
    assert ordered_losses.index("ppo_critic") < ordered_losses.index("ada_world") < ordered_losses.index("ppo_actor")
    assert all(
        ("ada_world" in slice_cfg.losses) == (slice_cfg.primary_policy == "learner0")
        for slice_cfg in tool.trajectory_isolation.slices
    )


def test_cogsguard_ada_world_recipe_accepts_loss_overrides() -> None:
    tool = cogsguard_ada_world.train(
        ada_world={
            "unroll_steps": 3,
            "lstm_width": 32,
            "loss_coef": 0.01,
        }
    )

    loss_cfg = tool.trainer.losses["ada_world"]
    assert isinstance(loss_cfg, AdaWorldLossConfig)
    assert loss_cfg.unroll_steps == 3
    assert loss_cfg.lstm_width == 32
    assert loss_cfg.loss_coef == 0.01


def test_cogsguard_ada_world_recipe_keeps_loss_on_student_slice_for_sliced_teacher() -> None:
    tool = cogsguard_ada_world.train(
        teacher=TeacherConfig(policy_uri="metta://policy/teacher", mode="scripted.eer_cloner.sliced")
    )

    slice_losses = {slice_cfg.name: slice_cfg.losses for slice_cfg in tool.trajectory_isolation.slices}
    assert "ada_world" in slice_losses["ppo"]
    assert all(("ada_world" in losses) == ("ppo_critic" in losses) for losses in slice_losses.values())
    assert tool.scheduler is not None
    assert {gate.loss_instance_name for gate in tool.scheduler.run_gates} == {"teacher_led", "student_led"}


def test_cogsguard_ada_world_recipe_exposes_teacher_override() -> None:
    assert "teacher" in inspect.signature(cogsguard_ada_world.train).parameters
