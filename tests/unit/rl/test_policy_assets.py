import pytest

from metta.rl.policy_assets import PolicyAssetConfig, PolicyAssetRegistry


def test_policy_asset_registry_rejects_duplicate_checkpoint_namespaces() -> None:
    with pytest.raises(ValueError, match="shared='shared' between 'miner' and 'aligner'"):
        PolicyAssetRegistry(
            configs={
                "miner": PolicyAssetConfig(uri="file:///tmp/shared/checkpoints/shared:v1.zip"),
                "aligner": PolicyAssetConfig(uri="file:///tmp/shared/checkpoints/shared:v2.zip"),
            },
            policies={"miner": object(), "aligner": object()},
        )
