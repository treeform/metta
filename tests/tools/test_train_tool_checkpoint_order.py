from __future__ import annotations

from types import SimpleNamespace

import torch

from metta.agent.policies.default import DefaultPolicyConfig
from metta.rl.checkpoint_manager import CheckpointManager
from metta.rl.policy_assets import PolicyAssetConfig, PolicyAssetRegistry
from metta.rl.system_config import SystemConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import Checkpointer, ContextCheckpointer, EvaluatorConfig
from metta.rl.training.training_environment import TrainingEnvironmentConfig
from metta.tools.train import TrainTool


class _FakeTrainer:
    def __init__(self) -> None:
        self.components: list[object] = []

    def register(self, component) -> None:
        self.components.append(component)


class _FakeDistributed:
    config = SimpleNamespace(device="cpu")

    def is_master(self) -> bool:
        return True


def test_register_components_saves_context_before_policy_checkpoints(tmp_path) -> None:
    run_name = "relh.cogsguard.cinky_teacher.50b.20260414c"
    system_cfg = SystemConfig(device="cpu", vectorization="serial", data_dir=tmp_path, seed=42, local_only=True)
    tool = TrainTool(
        run=run_name,
        system=system_cfg,
        trainer=TrainerConfig(batch_size=256, minibatch_size=256, bptt_horizon=256),
        training_env=TrainingEnvironmentConfig(
            num_workers=1,
            async_factor=1,
            forward_pass_minibatch_target_size=256,
            vectorization="serial",
            seed=42,
        ),
        evaluator=EvaluatorConfig(epoch_interval=0, evaluate_local=False),
        policy_assets={
            "learner0": PolicyAssetConfig(
                run=run_name,
                architecture=DefaultPolicyConfig(),
            )
        },
    )

    trainer = _FakeTrainer()
    distributed_helper = _FakeDistributed()
    checkpoint_manager = CheckpointManager(run=run_name, system_cfg=system_cfg)
    policy_assets = PolicyAssetRegistry(
        configs={"learner0": tool.policy_assets["learner0"]},
        policies={"learner0": object()},
    )

    tool._register_components(
        trainer=trainer,
        env=SimpleNamespace(),
        device=torch.device("cpu"),
        distributed_helper=distributed_helper,
        checkpoint_manager=checkpoint_manager,
        stats_client=None,
        policy_assets=policy_assets,
        run_name=run_name,
        wandb_run=None,
    )

    component_types = [type(component) for component in trainer.components]
    assert component_types.index(ContextCheckpointer) < component_types.index(Checkpointer)
