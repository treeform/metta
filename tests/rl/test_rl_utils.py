import torch
from tensordict import TensorDict
from torchrl.data import Composite, UnboundedContinuous

from metta.agent.mocks import MockAgent
from metta.rl.utils import forward_policy_for_training


class RecordingMockPolicy(MockAgent):
    def __init__(self) -> None:
        super().__init__()
        self.last_action: torch.Tensor | None = None

    def forward(self, td: TensorDict, action: torch.Tensor | None = None) -> TensorDict:
        self.last_action = action
        td["actions"] = torch.zeros(td.batch_size[0], dtype=torch.long)
        td["values"] = torch.zeros(td.batch_size[0], dtype=torch.float32)
        return td


def _policy_spec() -> Composite:
    return Composite(
        env_obs=UnboundedContinuous(shape=torch.Size([4]), dtype=torch.float32),
    )


def test_forward_policy_for_training_without_actions_skips_action_arg() -> None:
    policy = RecordingMockPolicy()
    minibatch = TensorDict(
        {"env_obs": torch.randn(2, 3, 4)},
        batch_size=[2, 3],
    )

    policy_td = forward_policy_for_training(policy, minibatch, _policy_spec())

    assert tuple(policy_td.batch_size) == (2, 3)
    assert policy.last_action is None


def test_forward_policy_for_training_concatenates_vibe_actions() -> None:
    policy = RecordingMockPolicy()
    minibatch = TensorDict(
        {
            "env_obs": torch.randn(2, 3, 4),
            "actions": torch.arange(6, dtype=torch.long).reshape(2, 3),
            "vibe_actions": (torch.arange(6, dtype=torch.long) + 10).reshape(2, 3),
        },
        batch_size=[2, 3],
    )

    forward_policy_for_training(policy, minibatch, _policy_spec())

    assert policy.last_action is not None
    assert tuple(policy.last_action.shape) == (6, 2)
    assert torch.equal(policy.last_action[:, 0], torch.arange(6, dtype=torch.long))
    assert torch.equal(policy.last_action[:, 1], torch.arange(10, 16, dtype=torch.long))
