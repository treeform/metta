from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from mettagrid.config.id_map import ObservationFeatureSpec
from mettagrid.policy.loader import initialize_or_load_policy
from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import AgentObservation, ObservationToken, Simulation
from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri


class FixedAssignmentCheckpointManifest(BaseModel):
    bundle_paths: list[str] = Field(min_length=1)
    assignments: list[int] = Field(min_length=1)
    policy_env_interface_path: str | None = None


class _FeatureRemappingAgentPolicy(AgentPolicy):
    def __init__(self, base_policy: AgentPolicy, feature_by_name: dict[str, ObservationFeatureSpec]) -> None:
        super().__init__(base_policy.policy_env_info)
        self._base_policy = base_policy
        self._feature_by_name = feature_by_name

    @property
    def infos(self) -> dict[str, object]:
        return self._base_policy.infos

    def step(self, obs: AgentObservation):
        remapped_tokens = []
        for token in obs.tokens:
            target_feature = self._feature_by_name.get(token.feature.name)
            if target_feature is None:
                continue
            remapped_tokens.append(
                ObservationToken(
                    feature=target_feature,
                    value=token.value,
                    raw_token=(token.raw_token[0], target_feature.id, token.raw_token[2]),
                )
            )
        return self._base_policy.step(AgentObservation(agent_id=obs.agent_id, tokens=remapped_tokens, talk=obs.talk))

    def reset(self, simulation: Simulation | None = None) -> None:
        self._base_policy.reset(simulation)


class FixedAssignmentCheckpointPolicy(MultiAgentPolicy):
    """Compose multiple checkpoint bundles into one policy via fixed agent assignments."""

    def __init__(self, policy_env_info: PolicyEnvInterface, device: str = "cpu", **kwargs: object) -> None:
        super().__init__(policy_env_info, device=device, **kwargs)
        self._device = device
        self._assignments: list[int] = []
        self._policies: list[MultiAgentPolicy] = []
        self._agent_policies: dict[int, AgentPolicy] = {}
        self._child_policy_env_info: PolicyEnvInterface | None = None
        self._feature_by_name: dict[str, ObservationFeatureSpec] | None = None

    def load_policy_data(self, policy_data_path: str) -> None:
        manifest_path = Path(policy_data_path).resolve()
        manifest = FixedAssignmentCheckpointManifest.model_validate_json(manifest_path.read_text())
        if len(manifest.assignments) != self.policy_env_info.num_agents:
            raise ValueError(f"Expected {self.policy_env_info.num_agents} assignments, got {len(manifest.assignments)}")

        bundle_root = manifest_path.parent
        self._child_policy_env_info = self._load_child_policy_env_info(manifest, bundle_root)
        self._feature_by_name = (
            {feature.name: feature for feature in self._child_policy_env_info.obs_features}
            if self._child_policy_env_info is not None
            else None
        )
        self._policies = [self._load_child_policy(bundle_root / bundle_path) for bundle_path in manifest.bundle_paths]
        invalid_assignments = [idx for idx in manifest.assignments if idx < 0 or idx >= len(self._policies)]
        if invalid_assignments:
            raise ValueError(
                f"Assignments must index bundled policies [0, {len(self._policies) - 1}], got {invalid_assignments}"
            )

        self._assignments = list(manifest.assignments)
        self._agent_policies.clear()

    def _load_child_policy_env_info(
        self,
        manifest: FixedAssignmentCheckpointManifest,
        bundle_root: Path,
    ) -> PolicyEnvInterface | None:
        if manifest.policy_env_interface_path is None:
            return None
        policy_env_info_path = (bundle_root / manifest.policy_env_interface_path).resolve()
        return PolicyEnvInterface.model_validate_json(policy_env_info_path.read_text())

    def _load_child_policy(self, bundle_path: Path) -> MultiAgentPolicy:
        spec = policy_spec_from_uri(bundle_path.resolve().as_uri(), device=self._device)
        policy_env_info = self._child_policy_env_info or self.policy_env_info
        policy = initialize_or_load_policy(policy_env_info, spec)
        policy.configure_action_timeout_ms(self.action_timeout_ms)
        return policy

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        if not self._policies:
            raise RuntimeError("Policy data must be loaded before requesting an agent policy")
        if agent_id not in self._agent_policies:
            policy_index = self._assignments[agent_id]
            agent_policy = self._policies[policy_index].agent_policy(agent_id)
            if self._feature_by_name is not None:
                agent_policy = _FeatureRemappingAgentPolicy(agent_policy, self._feature_by_name)
            self._agent_policies[agent_id] = agent_policy
        return self._agent_policies[agent_id]

    def configure_action_timeout_ms(self, action_timeout_ms: int) -> None:
        super().configure_action_timeout_ms(action_timeout_ms)
        for policy in self._policies:
            policy.configure_action_timeout_ms(action_timeout_ms)

    def reset(self) -> None:
        for policy in self._policies:
            policy.reset()
