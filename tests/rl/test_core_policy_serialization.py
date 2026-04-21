from __future__ import annotations

import pytest
from cortex import AxonCellConfig, RoutedAdapterConfig
from cortex.rl.feature_extractors import (
    BoxCNNFeatureExtractorConfig,
    BoxMLPFeatureExtractorConfig,
    TokenMLPFeatureExtractorConfig,
    TokenPerceiverFeatureExtractorConfig,
)
from cortex.stacks import build_cortex_auto_config

from metta.agent.components.drama.config import DramaWorldModelConfig
from metta.agent.policies.cognitive_substrate import CognitiveSubstratePolicyConfig
from metta.agent.policies.cortex import CortexBaseConfig
from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policies.drama_policy import DramaPolicyConfig
from metta.agent.policies.vit_future_attr_pred import ViTFutureAttrPredConfig
from metta.agent.policies.vit_quantile import ViTQuantileConfig
from metta.agent.policies.vit_shared_critic import ViTSharedCriticConfig
from metta.agent.policies.vit_size_2 import ViTSize2Config
from metta.agent.policy import PolicyArchitecture


def _token_perceiver_extractor() -> TokenPerceiverFeatureExtractorConfig:
    return TokenPerceiverFeatureExtractorConfig(latent_dim=96, num_latents=8, num_heads=2, num_layers=1)


def _assert_round_trip(
    cfg: PolicyArchitecture,
    *,
    expected_spec_substring: str | None = None,
) -> None:
    spec = cfg.to_spec()
    assert isinstance(spec, str) and len(spec) > 0
    if expected_spec_substring is not None:
        assert expected_spec_substring in spec

    reconstructed = PolicyArchitecture.from_spec(spec)
    assert isinstance(reconstructed, cfg.__class__)
    assert reconstructed.model_dump(mode="json") == cfg.model_dump(mode="json")


@pytest.mark.parametrize(
    ("cfg", "expected_spec_substring"),
    [
        pytest.param(
            DefaultPolicyConfig(cortex_routed_adapter=RoutedAdapterConfig(num_slots=8, rank=2)),
            None,
            id="routed-adapter",
        ),
        pytest.param(
            DefaultPolicyConfig(
                feature_extractor=TokenMLPFeatureExtractorConfig(output_dim=96, hidden_features=[128, 128])
            ),
            None,
            id="token-mlp-extractor",
        ),
        pytest.param(
            DefaultPolicyConfig(feature_extractor=BoxCNNFeatureExtractorConfig(output_dim=96, hidden_dim=192)),
            None,
            id="box-cnn-extractor",
        ),
        pytest.param(
            DefaultPolicyConfig(feature_extractor=BoxMLPFeatureExtractorConfig(output_dim=96, hidden_features=[192])),
            None,
            id="box-mlp-extractor",
        ),
        pytest.param(
            DefaultPolicyConfig(feature_extractor=_token_perceiver_extractor()),
            None,
            id="token-perceiver-extractor",
        ),
        pytest.param(
            DefaultPolicyConfig(cortex_cells=[AxonCellConfig()]),
            None,
            id="cortex-cells",
        ),
        pytest.param(
            DefaultPolicyConfig(
                feature_extractor=_token_perceiver_extractor(),
                cortex_stack_cfg=build_cortex_auto_config(d_hidden=96),
            ),
            None,
            id="explicit-cortex-stack",
        ),
        pytest.param(
            CognitiveSubstratePolicyConfig(
                feature_extractor=BoxMLPFeatureExtractorConfig(output_dim=64, hidden_features=[96]),
                substrate_compile=False,
                predictive_horizon=2,
            ),
            None,
            id="cognitive-substrate",
        ),
        pytest.param(DramaPolicyConfig(), None, id="drama-policy"),
        pytest.param(CortexBaseConfig(), "CortexBaseConfig", id="cortex-base"),
    ],
)
def test_policy_architecture_to_spec_round_trip(
    cfg: PolicyArchitecture,
    expected_spec_substring: str | None,
) -> None:
    _assert_round_trip(cfg, expected_spec_substring=expected_spec_substring)


def test_drama_world_model_config_has_no_dead_field_shims() -> None:
    assert "pool" not in DramaWorldModelConfig.model_fields
    assert "use_reward_token" not in DramaWorldModelConfig.model_fields
    assert "use_reset_token" not in DramaWorldModelConfig.model_fields


@pytest.mark.parametrize(
    "cfg",
    [
        DefaultPolicyConfig(),
        ViTSize2Config(),
        ViTQuantileConfig(),
        ViTSharedCriticConfig(),
        ViTFutureAttrPredConfig(),
    ],
)
def test_recurrent_policy_defaults_pass_state_during_training(cfg: PolicyArchitecture) -> None:
    assert cfg.pass_state_during_training is True


def test_drama_world_model_config_accepts_legacy_payload_and_normalizes_none() -> None:
    cfg = DramaWorldModelConfig.model_validate(
        {
            "pool": "mean",
            "use_reward_token": False,
            "use_reset_token": False,
            "ssm_cfg": None,
            "attn_layer_idx": None,
            "attn_cfg": None,
            "pff_cfg": None,
        }
    )

    assert cfg.ssm_cfg == {}
    assert cfg.attn_layer_idx == []
    assert cfg.attn_cfg == {}
    assert cfg.pff_cfg == {}
