from metta.rl.loss.cognitive_substrate.factory import build_cognitive_substrate_losses
from metta.rl.loss.cognitive_substrate.predictive import (
    CognitiveSubstratePredictiveLoss,
    CognitiveSubstratePredictiveLossConfig,
)
from metta.rl.loss.cognitive_substrate.successor_features import (
    CognitiveSubstrateSuccessorFeaturesLoss,
    CognitiveSubstrateSuccessorFeaturesLossConfig,
)

__all__ = [
    "build_cognitive_substrate_losses",
    "CognitiveSubstratePredictiveLoss",
    "CognitiveSubstratePredictiveLossConfig",
    "CognitiveSubstrateSuccessorFeaturesLoss",
    "CognitiveSubstrateSuccessorFeaturesLossConfig",
]
