from metta.agent.policies.default import DefaultPolicyConfig
from metta.rl.loss.dreamer_v3 import DreamerV3AuxConfig
from recipes.experiment import cogsguard_dreamer_v3


def test_cogsguard_dreamer_v3_recipe_adds_aux_loss_and_warmup_gates() -> None:
    tool = cogsguard_dreamer_v3.train()

    assert tool.trainer.losses.has_loss("dreamer_v3_aux")
    assert isinstance(tool.trainer.losses["dreamer_v3_aux"], DreamerV3AuxConfig)

    actor_slices = [slice_cfg for slice_cfg in tool.trajectory_isolation.slices if "ppo_actor" in slice_cfg.losses]
    assert actor_slices
    assert all("dreamer_v3_aux" in slice_cfg.losses for slice_cfg in actor_slices)

    assert tool.scheduler is not None
    dreamer_gates = [gate for gate in tool.scheduler.run_gates if gate.loss_instance_name == "dreamer_v3_aux"]
    assert {(gate.phase, gate.begin_at_step) for gate in dreamer_gates} == {
        ("rollout", 100_000_000),
        ("train", 100_000_000),
    }


def test_cogsguard_dreamer_v3_recipe_preserves_explicit_architecture() -> None:
    custom_arch = DefaultPolicyConfig(actor_hidden=192)

    tool = cogsguard_dreamer_v3.train(policy_architecture=custom_arch)

    assert tool.policy_assets["learner0"].architecture is custom_arch
