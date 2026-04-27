from __future__ import annotations

import math

import numpy as np
import torch
import torch.nn as nn
from pydantic import Field
from tensordict import TensorDict

from metta.agent.components.actor import ActionProbs, ActionProbsConfig
from metta.agent.policy import Policy, PolicyArchitecture
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


class BitWorldPufferConfig(PolicyArchitecture):
    """Feed-forward BitWorld policy matching BitWorld's native Puffer training policy."""

    class_path: str = "metta.agent.policies.bitworld.BitWorldPufferPolicy"
    hidden_size: int = Field(default=256, ge=1)
    action_probs_config: ActionProbsConfig = Field(default_factory=lambda: ActionProbsConfig(in_key="logits"))


class BitWorldPufferPolicy(Policy):
    def __init__(self, policy_env_info: PolicyEnvInterface, config: BitWorldPufferConfig | None = None):
        super().__init__(policy_env_info)
        self.config = config or BitWorldPufferConfig()
        self.action_space = policy_env_info.action_space
        self.obs_shape = tuple(int(dim) for dim in policy_env_info.observation_shape)
        self.obs_low = float(policy_env_info.observation_low or 0)
        self.obs_high = float(policy_env_info.observation_high or 255)
        self.obs_scale = max(1.0, self.obs_high - self.obs_low)

        hidden_size = int(self.config.hidden_size)
        if policy_env_info.observation_kind == "palette_screen":
            if len(self.obs_shape) != 3:
                raise ValueError(f"BitWorld palette_screen observations must have shape [C,H,W], got {self.obs_shape}")
            frame_stack, height, width = self.obs_shape
            self.encoder = nn.Sequential(
                nn.Conv2d(frame_stack, 32, kernel_size=8, stride=4),
                nn.ReLU(),
                nn.Conv2d(32, 64, kernel_size=4, stride=2),
                nn.ReLU(),
                nn.Conv2d(64, 64, kernel_size=3, stride=1),
                nn.ReLU(),
                nn.Flatten(),
            )
            with torch.no_grad():
                sample = torch.zeros(1, frame_stack, height, width)
                encoded_size = int(self.encoder(sample).shape[1])
        elif policy_env_info.observation_kind == "box":
            self.encoder = nn.Flatten()
            encoded_size = math.prod(self.obs_shape)
        else:
            raise ValueError(
                "BitWorldPufferPolicy supports only palette_screen and box observations, "
                f"got {policy_env_info.observation_kind!r}"
            )

        self.body = nn.Sequential(nn.Linear(encoded_size, hidden_size), nn.ReLU())
        self.actor = nn.Linear(hidden_size, int(self.action_space.n))
        self.value = nn.Linear(hidden_size, 1)
        self.gtd_aux = nn.Linear(hidden_size, 1)
        self.action_probs = ActionProbs(config=self.config.action_probs_config)
        self._init_weights()

    def _init_weights(self) -> None:
        for module in self.modules():
            if isinstance(module, (nn.Conv2d, nn.Linear)):
                nn.init.orthogonal_(module.weight, gain=np.sqrt(2.0))
                if module.bias is not None:
                    nn.init.zeros_(module.bias)
        nn.init.orthogonal_(self.actor.weight, gain=0.01)
        nn.init.zeros_(self.actor.bias)
        nn.init.orthogonal_(self.value.weight, gain=1.0)
        nn.init.zeros_(self.value.bias)
        nn.init.orthogonal_(self.gtd_aux.weight, gain=1.0)
        nn.init.zeros_(self.gtd_aux.bias)

    def forward(self, td: TensorDict, action: torch.Tensor | None = None) -> TensorDict:
        observations = td["env_obs"].to(torch.float32)
        observations = (observations - self.obs_low) / self.obs_scale
        policy_input = observations.reshape(-1, *self.obs_shape)
        core = self.body(self.encoder(policy_input))

        td["logits"] = self.actor(core)
        td["values"] = self.value(core).squeeze(-1)
        td["h_values"] = self.gtd_aux(core).squeeze(-1)
        self.action_probs(td, action)
        return td

    def initialize_to_environment(self, policy_env_info: PolicyEnvInterface, device: torch.device):
        self.to(device)
        self.action_probs.initialize_to_environment(policy_env_info, device)

    def reset_memory(self):
        return

    @property
    def device(self) -> torch.device:
        return next(self.parameters()).device
