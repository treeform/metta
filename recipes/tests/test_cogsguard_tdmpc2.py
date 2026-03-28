from metta.agent.policies.default import DefaultPolicyConfig
from metta.rl.loss.self_distillation import SelfDistillationConfig
from metta.rl.loss.tdmpc2 import TDMPC2AuxConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard_tdmpc2
from recipes.experiment.cogsguard import _vibe_actions_enabled


def test_cogsguard_tdmpc2_recipe_adds_aux_loss() -> None:
    tool = cogsguard_tdmpc2.train()

    assert tool.trainer.losses.has_loss("tdmpc2_aux")
    assert isinstance(tool.trainer.losses["tdmpc2_aux"], TDMPC2AuxConfig)
    assert tool.trainer.losses.has_loss("self_distillation")
    assert isinstance(tool.trainer.losses["self_distillation"], SelfDistillationConfig)
    assert tool.training_env.forward_pass_minibatch_target_size == 512
    assert tool.trainer.batch_size == 262_144
    assert tool.trainer.losses.has_loss("ppo_vibe_actor")
    assert "tdmpc2_aux" in tool.trajectory_isolation.slices[0].losses
    assert all(
        ("ppo_vibe_actor" in slice_cfg.losses) == ("ppo_actor" in slice_cfg.losses)
        for slice_cfg in tool.trajectory_isolation.slices
    )
    assert _vibe_actions_enabled(training_env_cfg=tool.training_env)
    assert tool.stats_reporter.progress_metric == "env_game/cogs/aligned.junction.held"


def test_cogsguard_tdmpc2_recipe_attaches_aux_loss_to_active_sliced_teacher_loss() -> None:
    tool = cogsguard_tdmpc2.train(
        teacher=TeacherConfig(policy_uri="metta://policy/teacher", mode="scripted.eer_cloner.sliced")
    )

    slice_losses = {slice_cfg.name: slice_cfg.losses for slice_cfg in tool.trajectory_isolation.slices}
    assert "tdmpc2_aux" in slice_losses["ppo"]
    assert all(("tdmpc2_aux" in losses) == ("ppo_critic" in losses) for losses in slice_losses.values())
    assert all(("ppo_vibe_actor" in losses) == ("ppo_actor" in losses) for losses in slice_losses.values())
    assert tool.scheduler is not None
    assert {gate.loss_instance_name for gate in tool.scheduler.run_gates} == {"teacher_led", "student_led"}


def test_cogsguard_tdmpc2_recipe_preserves_explicit_architecture() -> None:
    custom_arch = DefaultPolicyConfig(actor_hidden=192)

    tool = cogsguard_tdmpc2.train(policy_architecture=custom_arch)

    assert tool.policy_assets["learner0"].architecture is custom_arch
