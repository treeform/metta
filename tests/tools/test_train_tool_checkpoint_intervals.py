from __future__ import annotations

from metta.agent.policies.default import DefaultPolicyConfig
from metta.rl.policy_assets import PolicyAssetConfig
from metta.rl.system_config import SystemConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import CheckpointerConfig, EvaluatorConfig
from metta.rl.training.training_environment import TrainingEnvironmentConfig
from metta.tools.train import TrainTool


def test_apply_defaults_does_not_couple_checkpointer_to_evaluator_interval(tmp_path) -> None:
    tool = TrainTool(
        run="relh.scheduler.interval.test",
        disable_macbook_optimize=True,
        system=SystemConfig(device="cpu", vectorization="serial", data_dir=tmp_path, seed=42, local_only=True),
        trainer=TrainerConfig(batch_size=256, minibatch_size=256, bptt_horizon=256),
        training_env=TrainingEnvironmentConfig(
            num_workers=1,
            async_factor=1,
            forward_pass_minibatch_target_size=256,
            vectorization="serial",
            seed=42,
        ),
        evaluator=EvaluatorConfig(epoch_interval=9_999, evaluate_local=False),
        checkpointer=CheckpointerConfig(epoch_interval=30),
        policy_assets={
            "learner0": PolicyAssetConfig(
                run="relh.scheduler.interval.test",
                architecture=DefaultPolicyConfig(),
            )
        },
    )

    tool.apply_defaults_and_mutations({})

    assert tool.evaluator.epoch_interval == 9_999
    assert tool.checkpointer.epoch_interval == 30
