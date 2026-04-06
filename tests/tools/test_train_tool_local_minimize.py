from types import SimpleNamespace

import pytest
import torch

import metta.tools.train as train_mod
from metta.rl.curriculum import Curriculum
from metta.rl.training.batch import calculate_batch_sizes
from recipes.experiment import cogsguard
from recipes.game import hunger


@pytest.mark.parametrize(
    ("total_parallel_agents", "expected_minibatch_size"),
    [
        (8_160, 15_360),
        (8_192, 16_384),
    ],
)
def test_initialize_trainer_aligns_minibatch_size_to_valid_divisor(
    monkeypatch: pytest.MonkeyPatch,
    total_parallel_agents: int,
    expected_minibatch_size: int,
) -> None:
    tool = hunger.train(num_agents=40, max_steps=250)
    tool.trainer = tool.trainer.model_copy(
        update={
            "batch_size": 1,
            "minibatch_size": 16_384,
            "bptt_horizon": 256,
        }
    )

    captured_cfg = None

    class _FakeTrainer:
        def __init__(self, cfg, env, **kwargs):
            nonlocal captured_cfg
            captured_cfg = cfg

    monkeypatch.setattr(train_mod, "Trainer", _FakeTrainer)
    tool._initialize_trainer(
        SimpleNamespace(total_parallel_agents=total_parallel_agents),
        policy_assets=SimpleNamespace(),
        distributed_helper=SimpleNamespace(),
        device=torch.device("cpu"),
    )

    assert captured_cfg is not None
    assert captured_cfg.batch_size == total_parallel_agents * 256
    assert captured_cfg.minibatch_size == expected_minibatch_size


def test_minimize_config_keeps_agent_aligned_batch_sizes() -> None:
    tool = cogsguard.train()
    tool._minimize_config_for_debugging()

    env_cfg = Curriculum(tool.training_env.curriculum).get_task().config
    num_agents = int(env_cfg.game.num_agents)
    num_workers = 1 if tool.training_env.vectorization == "serial" else tool.training_env.num_workers
    _, _, num_envs = calculate_batch_sizes(
        forward_pass_minibatch_target_size=tool.training_env.forward_pass_minibatch_target_size,
        num_agents=num_agents,
        num_workers=num_workers,
        async_factor=tool.training_env.async_factor,
    )
    expected_batch_size = num_envs * num_agents * tool.trainer.bptt_horizon

    assert tool.trainer.batch_size == expected_batch_size
    assert tool.trainer.minibatch_size == expected_batch_size


def test_minimize_config_handles_non_divisible_initial_batches() -> None:
    tool = hunger.train(num_agents=40, max_steps=250)
    tool._minimize_config_for_debugging()
    assert tool.trainer.batch_size == tool.trainer.minibatch_size
