from cortex.rl.feature_extractors import token_feature_extractor_max_tokens

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policies.puffer_default import PufferDefaultConfig
from metta.agent.policies.puffer_lstm import PufferLSTMConfig
from metta.agent.policies.vit_future_attr_pred import ViTFutureAttrPredConfig
from metta.agent.policies.vit_shared_critic import ViTSharedCriticConfig


def test_default_token_policy_configs_use_300_tokens() -> None:
    assert token_feature_extractor_max_tokens(DefaultPolicyConfig().feature_extractor) == 300
    puffer_default_extractor = PufferDefaultConfig().feature_extractor
    assert puffer_default_extractor is not None
    assert token_feature_extractor_max_tokens(puffer_default_extractor) == 300
    puffer_lstm_extractor = PufferLSTMConfig().feature_extractor
    assert puffer_lstm_extractor is not None
    assert token_feature_extractor_max_tokens(puffer_lstm_extractor) == 300
    assert ViTSharedCriticConfig().max_tokens == 300
    assert ViTFutureAttrPredConfig().max_tokens == 300
