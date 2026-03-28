from __future__ import annotations

from pydantic import Field

from metta.agent.components.actor import ActorHeadConfig
from metta.agent.components.misc import MLPConfig
from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import Policy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


class DefaultFutureLatentConfig(DefaultPolicyConfig):
    """DefaultPolicyConfig with an additional future-latent prediction head."""

    future_latent_hidden: int = Field(default=256, ge=1)

    def make_policy(self, policy_env_info: PolicyEnvInterface) -> Policy:
        if self.components:
            return super().make_policy(policy_env_info)

        base_cfg = DefaultPolicyConfig.model_validate(
            self.model_dump(
                mode="python",
                exclude={"future_latent_hidden", "components"},
            )
        )
        base_cfg.components = []
        base_cfg.action_probs_config = self.action_probs_config.model_copy(deep=True)
        base_cfg.make_policy(policy_env_info)

        components = list(base_cfg.components)
        core_dim = next(
            (
                component.in_features
                for component in components
                if isinstance(component, MLPConfig) and component.name == "actor_mlp"
            ),
            None,
        )
        if core_dim is None:
            raise ValueError("DefaultFutureLatentConfig requires an actor_mlp component with defined in_features")

        future_latent_head = MLPConfig(
            in_key="core",
            out_key="future_latent_pred",
            name="future_latent_pred_head",
            in_features=core_dim,
            hidden_features=[self.future_latent_hidden],
            out_features=core_dim,
        )
        actor_head_idx = next(
            (
                idx
                for idx, component in enumerate(components)
                if isinstance(component, ActorHeadConfig) and component.action_space == "non_vibe"
            ),
            len(components),
        )
        components.insert(actor_head_idx, future_latent_head)

        self.action_probs_config = base_cfg.action_probs_config
        self.components = components
        return super().make_policy(policy_env_info)


__all__ = ["DefaultFutureLatentConfig"]
