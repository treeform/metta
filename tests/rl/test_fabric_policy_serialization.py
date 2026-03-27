from __future__ import annotations

from metta.agent.policies.fabric import FabricPolicyConfig
from metta.agent.policy import PolicyArchitecture


def test_fabric_policy_config_round_trip() -> None:
    cfg = FabricPolicyConfig()

    spec = cfg.to_spec()
    reconstructed = PolicyArchitecture.from_spec(spec)

    assert isinstance(reconstructed, FabricPolicyConfig)
    assert reconstructed.model_dump(mode="json") == cfg.model_dump(mode="json")
