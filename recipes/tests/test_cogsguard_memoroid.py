from __future__ import annotations

from cortex.cells import AxonCellConfig, mLSTMCellConfig, sLSTMCellConfig

from cogames.games.cogs_vs_clips.game.clips import ClipsConfig, ClipsVariant
from cogames.games.cogs_vs_clips.game.days import DayConfig, DaysVariant
from cogames.games.cogs_vs_clips.train.cvc_curriculum import EventProfile
from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policies.memoroid import MemoroidPolicyConfig
from recipes.experiment import cogsguard_memoroid
from recipes.experiment.architectures import get_architecture


def test_memoroid_policy_defaults_to_memoroid_cells() -> None:
    cfg = MemoroidPolicyConfig()

    assert cfg.pass_state_during_training is True
    assert cfg.cortex_num_layers == 1
    assert cfg.cortex_cells is not None
    assert isinstance(cfg.cortex_cells[0], AxonCellConfig)
    assert any(isinstance(cell, mLSTMCellConfig) for cell in cfg.cortex_cells)
    assert any(isinstance(cell, sLSTMCellConfig) for cell in cfg.cortex_cells)


def test_cogsguard_memoroid_train_defaults_to_memoroid_architecture() -> None:
    tool = cogsguard_memoroid.train()

    architecture = tool.policy_assets["learner0"].architecture

    assert isinstance(architecture, MemoroidPolicyConfig)
    assert architecture.pass_state_during_training is True
    assert architecture.cortex_num_layers == 1
    assert tool.trainer.optimizer.weight_decay == 0.01
    assert tool.trainer.optimizer.momentum == 0.9
    assert tool.trainer.optimizer.eps == 5.0833278919526e-07
    assert tool.trainer.optimizer.warmup_steps == 1000


def test_cogsguard_memoroid_train_uses_explicit_architecture() -> None:
    custom_arch = DefaultPolicyConfig()
    tool = cogsguard_memoroid.train(policy_architecture=custom_arch)

    assert tool.policy_assets["learner0"].architecture is custom_arch


def test_cogsguard_memoroid_train_forwards_teacher_and_variants() -> None:
    teacher_uri = "metta://policy/nlanky?miner=4&aligner=2&scrambler=2&disable_role_switching=1"
    tool = cogsguard_memoroid.train(
        teacher={
            "policy_uri": teacher_uri,
            "mode": "scripted.supervisor.mixed",
            "steps": 10_000_000_000,
        },
        variants=["milestones"],
        event_profiles=[
            EventProfile(
                "events_no_clips",
                variants=(
                    ClipsVariant(num_ships=0, clips_config=ClipsConfig(disabled=True)),
                    DaysVariant(days_config=DayConfig(day_length=200)),
                ),
            )
        ],
        routed_adapter={"enabled": False},
    )

    assert tool.training_env.supervisor_policy_uri == teacher_uri
    assert tool.scheduler is not None


def test_cogsguard_memoroid_train_applies_decision_gate(monkeypatch) -> None:
    monkeypatch.setenv("WORLD_SIZE", "4")

    tool = cogsguard_memoroid.train(
        total_timesteps=5_000_000_000,
        decision_gate_steps=100_000_000,
        stop_after_decision_gate=True,
    )

    assert tool.trainer.total_timesteps == 100_000_000
    assert tool.evaluator.epoch_interval == 48
    assert tool.checkpointer.epoch_interval == 30
    assert tool.wandb_aborter.epoch_interval == 1


def test_cogsguard_memoroid_decision_gate_uses_global_batch_steps_for_per_rank_batches(monkeypatch) -> None:
    monkeypatch.setenv("WORLD_SIZE", "4")

    tool = cogsguard_memoroid.train(total_timesteps=5_000_000_000)
    tool.trainer.scale_batches_by_world_size = True
    tool.trainer.batch_size = tool.trainer.batch_size // 4

    cogsguard_memoroid._apply_decision_gate(
        tool,
        decision_gate_steps=100_000_000,
        stop_after_decision_gate=False,
    )

    assert tool.evaluator.epoch_interval == 48
    assert tool.checkpointer.epoch_interval == 30
    assert tool.wandb_aborter.epoch_interval == 1


def test_architecture_registry_exposes_memoroid() -> None:
    assert isinstance(get_architecture("memoroid"), MemoroidPolicyConfig)
