import torch
from glp.core.protocols import PolicyProvider, ReplayBuffer, TrainingContext
from tensordict import TensorDict


class FakePolicyProvider:
    def __init__(self) -> None:
        self._policies: dict[str, object] = {}

    def get(self, name: str) -> object | None:
        return self._policies.get(name)


class FakeReplayBuffer:
    def __init__(self) -> None:
        self.buffer = TensorDict({"x": torch.zeros(2)}, batch_size=[2])
        self.last_indices: torch.Tensor | None = None
        self.last_data: TensorDict | None = None

    def update(self, indices: torch.Tensor, data: TensorDict) -> None:
        self.last_indices = indices
        self.last_data = data


class MissingBufferReplay:
    def update(self, indices: torch.Tensor, data: TensorDict) -> None:
        del indices, data


class FakeTrainingContext:
    def __init__(
        self,
        *,
        epoch: int = 0,
        agent_step: int = 0,
        policy_assets: FakePolicyProvider | None = None,
    ) -> None:
        self.epoch = epoch
        self.agent_step = agent_step
        self.policy_assets = policy_assets or FakePolicyProvider()


class MissingPolicyAssetsContext:
    def __init__(self) -> None:
        self.epoch = 0
        self.agent_step = 0


def test_policy_provider_protocol():
    provider = FakePolicyProvider()
    assert isinstance(provider, PolicyProvider)


def test_replay_buffer_protocol():
    buf = FakeReplayBuffer()
    assert isinstance(buf, ReplayBuffer)
    assert isinstance(buf.buffer, TensorDict)
    indices = torch.tensor([0, 1])
    data = TensorDict({"x": torch.zeros(2)}, batch_size=[2])
    buf.update(indices, data)
    assert buf.last_indices is not None


def test_replay_buffer_protocol_requires_buffer_attribute():
    assert not isinstance(MissingBufferReplay(), ReplayBuffer)


def test_training_context_protocol():
    ctx = FakeTrainingContext(epoch=5, agent_step=100)
    assert isinstance(ctx, TrainingContext)
    assert ctx.epoch == 5
    assert ctx.agent_step == 100
    assert not hasattr(ctx, "loss_run_gates")


def test_training_context_requires_policy_assets():
    assert not isinstance(MissingPolicyAssetsContext(), TrainingContext)
