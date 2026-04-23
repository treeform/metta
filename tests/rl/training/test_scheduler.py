from types import SimpleNamespace

import pytest

from metta.rl.loss.action_supervised import ActionSupervised
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training.scheduler import LossRunGate, LossScheduler, SchedulerConfig, ScheduleRule


class _DriverEnv:
    def __init__(self) -> None:
        self.disable_supervisor_calls = 0

    def disable_supervisor(self) -> None:
        self.disable_supervisor_calls += 1


def test_loss_scheduler_disables_live_supervisor_without_train_tool_config() -> None:
    driver_env = _DriverEnv()
    scheduler = LossScheduler(
        SchedulerConfig(
            run_gates=[
                LossRunGate(
                    loss_instance_name="supervisor",
                    phase="rollout",
                    begin_at_epoch=1,
                )
            ]
        )
    )
    context = SimpleNamespace(
        epoch=0,
        agent_step=0,
        loss_run_gates={},
        losses={"supervisor": ActionSupervised.__new__(ActionSupervised)},
        env=SimpleNamespace(driver_env=driver_env),
        policy_assets=SimpleNamespace(configs={}, policies={}),
        config=TrainerConfig(),
        trajectory_isolation=None,
    )

    assert not hasattr(context.config, "training_env")

    scheduler.register(context)

    assert context.loss_run_gates == {"supervisor": {"rollout": False}}
    assert driver_env.disable_supervisor_calls == 1


def test_loss_scheduler_rejects_training_env_rules() -> None:
    scheduler = LossScheduler(
        SchedulerConfig(
            rules=[
                ScheduleRule(
                    target_path="training_env.async_factor",
                    mode="progress",
                    start_value=1.0,
                    end_value=3.0,
                    start_epoch=0,
                    end_epoch=2,
                )
            ]
        )
    )
    context = SimpleNamespace(
        epoch=1,
        agent_step=0,
        loss_run_gates={},
        losses={},
        env=SimpleNamespace(driver_env=None),
        policy_assets=SimpleNamespace(configs={}, policies={}),
        config=TrainerConfig(),
        trajectory_isolation=None,
    )

    with pytest.raises(ValueError, match="training_env"):
        scheduler.register(context)


def test_loss_scheduler_updates_root_level_trainer_config_targets() -> None:
    config = SimpleNamespace(update_epochs=1)
    scheduler = LossScheduler(
        SchedulerConfig(
            rules=[
                ScheduleRule(
                    target_path="update_epochs",
                    mode="progress",
                    start_value=1.0,
                    end_value=3.0,
                    start_epoch=0,
                    end_epoch=2,
                )
            ]
        )
    )
    context = SimpleNamespace(
        epoch=1,
        agent_step=0,
        loss_run_gates={},
        losses={},
        env=SimpleNamespace(driver_env=None),
        policy_assets=SimpleNamespace(configs={}, policies={}),
        config=config,
        trajectory_isolation=None,
    )

    scheduler.register(context)

    assert context.config.update_epochs == 2.0
