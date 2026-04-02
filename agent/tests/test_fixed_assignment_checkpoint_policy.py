from __future__ import annotations

from pathlib import Path

import pytest

from metta.agent.policies.fixed_assignment_checkpoint import (
    FixedAssignmentCheckpointManifest,
    FixedAssignmentCheckpointPolicy,
)
from mettagrid.config.id_map import ObservationFeatureSpec
from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action, AgentObservation, ObservationToken


class _FakeAgentPolicy(AgentPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface, label: str) -> None:
        super().__init__(policy_env_info)
        self.label = label

    def step(self, obs):  # type: ignore[override]
        return Action(name=self.label)


class _RecordingAgentPolicy(AgentPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface) -> None:
        super().__init__(policy_env_info)
        self.last_obs: AgentObservation | None = None

    def step(self, obs):  # type: ignore[override]
        self.last_obs = obs
        return Action(name="noop")


class _FakeMultiAgentPolicy(MultiAgentPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface, label: str) -> None:
        super().__init__(policy_env_info)
        self.label = label
        self.timeout_ms: int | None = None
        self.recording_agent = _RecordingAgentPolicy(policy_env_info)

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        if self.label == "recording_bundle":
            return self.recording_agent
        return _FakeAgentPolicy(self.policy_env_info, f"{self.label}:{agent_id}")

    def configure_action_timeout_ms(self, action_timeout_ms: int) -> None:
        super().configure_action_timeout_ms(action_timeout_ms)
        self.timeout_ms = action_timeout_ms


def _make_policy_env_info() -> PolicyEnvInterface:
    from mettagrid.config.mettagrid_config import MettaGridConfig  # noqa: PLC0415

    cfg = MettaGridConfig()
    cfg.game.num_agents = 4
    return PolicyEnvInterface.from_mg_cfg(cfg)


def test_fixed_assignment_checkpoint_policy_routes_agents(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manifest = FixedAssignmentCheckpointManifest(
        bundle_paths=["miner_bundle", "aligner_bundle"],
        assignments=[0, 0, 1, 1],
    )
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json())
    (tmp_path / "miner_bundle").mkdir()
    (tmp_path / "aligner_bundle").mkdir()

    monkeypatch.setattr(
        "metta.agent.policies.fixed_assignment_checkpoint.policy_spec_from_uri",
        lambda uri, device="cpu": uri,
    )

    created_labels: list[str] = []

    def _fake_initialize_or_load_policy(policy_env_info: PolicyEnvInterface, spec: str) -> MultiAgentPolicy:
        label = Path(spec.removeprefix("file://")).name
        created_labels.append(label)
        return _FakeMultiAgentPolicy(policy_env_info, label)

    monkeypatch.setattr(
        "metta.agent.policies.fixed_assignment_checkpoint.initialize_or_load_policy",
        _fake_initialize_or_load_policy,
    )

    policy = FixedAssignmentCheckpointPolicy(_make_policy_env_info())
    policy.configure_action_timeout_ms(4321)
    policy.load_policy_data(str(manifest_path))

    observations = [AgentObservation(agent_id=agent_id, tokens=[]) for agent_id in range(4)]

    assert created_labels == ["miner_bundle", "aligner_bundle"]
    assert policy.agent_policy(0).step(observations[0]).name == "miner_bundle:0"
    assert policy.agent_policy(1).step(observations[1]).name == "miner_bundle:1"
    assert policy.agent_policy(2).step(observations[2]).name == "aligner_bundle:2"
    assert policy.agent_policy(3).step(observations[3]).name == "aligner_bundle:3"


def test_fixed_assignment_checkpoint_policy_rejects_bad_assignment_count(tmp_path: Path) -> None:
    manifest = FixedAssignmentCheckpointManifest(bundle_paths=["miner_bundle"], assignments=[0])
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json())

    policy = FixedAssignmentCheckpointPolicy(_make_policy_env_info())
    with pytest.raises(ValueError, match="Expected .* assignments"):
        policy.load_policy_data(str(manifest_path))


def test_fixed_assignment_checkpoint_policy_remaps_feature_ids(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    live_env = _make_policy_env_info()
    training_env = live_env.model_copy(
        update={
            "obs_features": [
                ObservationFeatureSpec(id=10, name="agent:group", normalization=1.0),
                ObservationFeatureSpec(id=11, name="episode_completion_pct", normalization=1.0),
                *live_env.obs_features[2:],
            ]
        }
    )
    training_env_path = tmp_path / "policy_env_info.json"
    training_env_path.write_text(training_env.model_dump_json())

    manifest = FixedAssignmentCheckpointManifest(
        bundle_paths=["recording_bundle"],
        assignments=[0, 0, 0, 0],
        policy_env_interface_path=training_env_path.name,
    )
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json())
    (tmp_path / "recording_bundle").mkdir()

    monkeypatch.setattr(
        "metta.agent.policies.fixed_assignment_checkpoint.policy_spec_from_uri",
        lambda uri, device="cpu": uri,
    )

    fake_policy = _FakeMultiAgentPolicy(training_env, "recording_bundle")
    monkeypatch.setattr(
        "metta.agent.policies.fixed_assignment_checkpoint.initialize_or_load_policy",
        lambda policy_env_info, spec: fake_policy,
    )

    policy = FixedAssignmentCheckpointPolicy(live_env)
    policy.load_policy_data(str(manifest_path))

    current_feature = live_env.obs_features[0]
    agent_obs = AgentObservation(
        agent_id=0,
        tokens=[
            ObservationToken(
                feature=current_feature,
                value=7,
                raw_token=(254, current_feature.id, 7),
            )
        ],
    )
    policy.agent_policy(0).step(agent_obs)

    assert fake_policy.recording_agent.last_obs is not None
    assert fake_policy.recording_agent.last_obs.tokens[0].feature.id == 10
    assert fake_policy.recording_agent.last_obs.tokens[0].raw_token == (254, 10, 7)
