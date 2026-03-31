from __future__ import annotations

from types import SimpleNamespace

import torch
from tensordict import TensorDict

from metta.agent.policies.cognitive_substrate import predictive_action_head_logits_key
from metta.rl.loss.cognitive_substrate import CognitiveSubstratePredictiveLossConfig


def test_cognitive_substrate_aux_loss_aligns_reward_targets_to_transition_step() -> None:
    cfg = CognitiveSubstratePredictiveLossConfig(
        loss_coef=1.0,
        latent_coef=0.0,
        reward_coef=1.0,
        value_coef=0.0,
        action_head_policy_coefs=[0.0],
    )
    loss = cfg.create(
        policy_assets=SimpleNamespace(),
        trainer_cfg=SimpleNamespace(),
        env=SimpleNamespace(),
        device=torch.device("cpu"),
        instance_name="cognitive_substrate_predictive",
    )

    rewards = torch.tensor([[1.0, 2.0, 3.0, 4.0]], dtype=torch.float32)
    policy_td = TensorDict(
        {
            "cognitive_substrate_z": torch.zeros((1, 4, 1), dtype=torch.float32),
            "cognitive_substrate_pred_latents": torch.zeros((1, 4, 2, 1), dtype=torch.float32),
            "cognitive_substrate_pred_rewards": torch.tensor(
                [[[1.0, 2.0], [2.0, 3.0], [3.0, 9.0], [9.0, 9.0]]],
                dtype=torch.float32,
            ),
            "cognitive_substrate_pred_values": torch.zeros((1, 4, 2), dtype=torch.float32),
            predictive_action_head_logits_key(0): torch.zeros((1, 4, 2, 2), dtype=torch.float32),
            "full_log_probs": torch.zeros((1, 4, 2), dtype=torch.float32),
            "values": torch.zeros((1, 4), dtype=torch.float32),
        },
        batch_size=[1, 4],
    )
    sampled_mb = TensorDict(
        {
            "rewards": rewards.clone(),
            "extrinsic_rewards": rewards.clone(),
            "values": torch.zeros((1, 4), dtype=torch.float32),
            "dones": torch.zeros((1, 4), dtype=torch.float32),
            "truncateds": torch.zeros((1, 4), dtype=torch.float32),
        },
        batch_size=[1, 4],
    )
    shared_loss_data = TensorDict(
        {
            "policy_td": policy_td,
            "sampled_mb": sampled_mb,
            "advantages": torch.zeros((1, 4), dtype=torch.float32),
        },
        batch_size=[],
    )

    train_loss, _, _ = loss.run_train(shared_loss_data, context=SimpleNamespace(), mb_idx=0)

    assert torch.isclose(train_loss, torch.tensor(0.0))
