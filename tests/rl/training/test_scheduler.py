from types import SimpleNamespace

from metta.rl.loss.action_supervised import ActionSupervised
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training.scheduler import LossRunGate, LossScheduler, SchedulerConfig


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
    )

    assert not hasattr(context.config, "training_env")

    scheduler.register(context)

    assert context.loss_run_gates == {"supervisor": {"rollout": False}}
    assert driver_env.disable_supervisor_calls == 1
