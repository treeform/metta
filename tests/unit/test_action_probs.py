import numpy as np
import torch
from gymnasium import spaces
from tensordict import TensorDict

from metta.agent.components.actor import ActionProbs, ActionProbsConfig
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def _env_info(action_count: int) -> PolicyEnvInterface:
    return PolicyEnvInterface.from_spaces(
        observation_space=spaces.Box(low=0.0, high=1.0, shape=(1,), dtype=np.float32),
        action_space=spaces.Discrete(action_count),
        num_agents=1,
    )


def test_action_probs_keeps_actions_above_legacy_mettagrid_count() -> None:
    action_probs = ActionProbs(ActionProbsConfig(in_key="logits"))
    action_probs.initialize_to_environment(_env_info(27), torch.device("cpu"))
    td = TensorDict({"logits": torch.zeros((1, 27), dtype=torch.float32)}, batch_size=[1])

    action_probs.forward(td, torch.tensor([26]))

    assert torch.isfinite(td["full_log_probs"][0, 26])
    assert torch.isfinite(td["act_log_prob"][0])


def test_action_probs_masks_padded_logits_after_env_action_count() -> None:
    action_probs = ActionProbs(ActionProbsConfig(in_key="logits"))
    action_probs.initialize_to_environment(_env_info(3), torch.device("cpu"))
    td = TensorDict({"logits": torch.tensor([[0.0, 0.0, 0.0, 100.0, 100.0]])}, batch_size=[1])

    action_probs.forward(td, torch.tensor([2]))

    assert td["full_log_probs"][0, 3] < -1e8
    assert td["full_log_probs"][0, 4] < -1e8
