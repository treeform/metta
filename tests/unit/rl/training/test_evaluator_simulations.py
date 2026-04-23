import hashlib
import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import torch

from metta.rl.policy_assets import PolicyAssetConfig, PolicyAssetRegistry
from metta.rl.training.evaluator import POLICY_NAME_MAX_LENGTH, Evaluator, EvaluatorConfig, _resolve_eval_policy_uri
from metta.sim.simulation_config import SimulationConfig
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.policy.policy import PolicySpec


class _FakeTask:
    def __init__(self, env_cfg: MettaGridConfig):
        self.config = env_cfg


class _FakeStatsClient:
    def __init__(self) -> None:
        self.created_policy_names: list[str] = []

    def create_policy(self, name: str, attributes: dict, is_system_policy: bool):
        self.created_policy_names.append(name)
        return SimpleNamespace(id=uuid.uuid4())

    def create_policy_version(self, **_: object):
        return SimpleNamespace(id=uuid.uuid4())


def _make_evaluator(cfg: EvaluatorConfig) -> Evaluator:
    return Evaluator(config=cfg, device=torch.device("cpu"), seed=0, run_name="test", stats_client=None)


def _make_policy_assets(**configs: PolicyAssetConfig) -> PolicyAssetRegistry:
    return PolicyAssetRegistry(configs=configs, policies={name: object() for name in configs})


def _created_policy_name(
    *,
    run_name: str,
    policy_name: str,
    policy_uri: str,
    **configs: PolicyAssetConfig,
) -> str:
    evaluator = _make_evaluator(EvaluatorConfig(epoch_interval=1, evaluate_local=False, skip_git_check=True))
    evaluator._run_name = run_name
    evaluator._context = SimpleNamespace(policy_assets=_make_policy_assets(**configs))
    stats_client = _FakeStatsClient()
    evaluator._create_policy_version(
        stats_client=stats_client,
        policy_name=policy_name,
        policy_spec=PolicySpec(class_path="dummy.Policy", data_path=None, init_kwargs={}),
        policy_uri=policy_uri,
        epoch=100,
        agent_step=12345,
    )
    return stats_client.created_policy_names[0]


def test_build_simulations_defaults_to_curriculum_tasks() -> None:
    env_cfg = MettaGridConfig.EmptyRoom(num_agents=1)
    curriculum = Mock()
    curriculum.get_task.side_effect = [_FakeTask(env_cfg), _FakeTask(env_cfg)]

    cfg = EvaluatorConfig(
        epoch_interval=1,
        evaluate_local=False,
        replay_dir="replays",
        num_training_tasks=2,
        skip_git_check=True,
    )

    evaluator = _make_evaluator(cfg)
    sims = evaluator._build_simulations(curriculum)

    assert len(sims) == 2
    assert all(sim.suite == "training" for sim in sims)
    assert [sim.name for sim in sims] == ["train_task_0", "train_task_1"]
    # Ensure env configs are deep copies
    for sim in sims:
        assert sim.env is not env_cfg
        assert sim.env.model_dump() == env_cfg.model_dump()


def test_build_simulations_respects_training_replay_overrides() -> None:
    env_cfg = MettaGridConfig.EmptyRoom(num_agents=2)
    custom_sim = SimulationConfig(suite="custom", name="custom_env", env=env_cfg)
    curriculum = Mock()

    cfg = EvaluatorConfig(
        epoch_interval=1,
        evaluate_local=False,
        replay_dir="replays",
        num_training_tasks=2,
        training_replay_envs=[custom_sim],
        skip_git_check=True,
    )

    evaluator = _make_evaluator(cfg)
    sims = evaluator._build_simulations(curriculum)

    curriculum.get_task.assert_not_called()
    assert len(sims) == 1
    sim = sims[0]
    assert sim is not custom_sim
    assert sim.model_dump() == custom_sim.model_dump()


def test_create_policy_version_uses_run_name_for_single_trainable_policy() -> None:
    long_run_name = (
        "relh1.cogsguard.supervisor.nlanky_m4_a2_s2_no_switch.routed_r8.no_clips.aligner_miner_scrambler.t50b.v5"
    )
    observatory_name = _created_policy_name(
        run_name=long_run_name,
        policy_name="learner0",
        policy_uri="file:///tmp/checkpoints/learner0:v100.zip",
        learner0=PolicyAssetConfig(uri="file:///tmp/checkpoints/learner0:v100.zip"),
    )

    assert observatory_name == "relh1.cogsguard.supervisor.nlanky_m4_a2_s2_no_switch.ro-b500a277"
    assert len(observatory_name) <= POLICY_NAME_MAX_LENGTH


def test_create_policy_version_uses_per_policy_namespace_for_multi_policy_training() -> None:
    assert (
        _created_policy_name(
            run_name="shared.run",
            policy_name="miner",
            policy_uri="file:///tmp/checkpoints/run.alpha.miner.policy:v100.zip",
            miner=PolicyAssetConfig(uri="file:///tmp/checkpoints/run.alpha.miner.policy:v100.zip"),
            aligner=PolicyAssetConfig(uri="file:///tmp/checkpoints/run.alpha.aligner.policy:v100.zip"),
        )
        == "run.alpha.miner.policy"
    )


def test_create_policy_version_disambiguates_normalized_run_names() -> None:
    colon_name = "foo:bar"
    assert (
        _created_policy_name(
            run_name=colon_name,
            policy_name="learner0",
            policy_uri="file:///tmp/checkpoints/learner0:v100.zip",
            learner0=PolicyAssetConfig(uri="file:///tmp/checkpoints/learner0:v100.zip"),
        )
        == f"foo_bar-{hashlib.sha1(colon_name.encode()).hexdigest()[:8]}"
    )
    assert (
        _created_policy_name(
            run_name="foo_bar",
            policy_name="learner0",
            policy_uri="file:///tmp/checkpoints/learner0:v100.zip",
            learner0=PolicyAssetConfig(uri="file:///tmp/checkpoints/learner0:v100.zip"),
        )
        == "foo_bar"
    )


def test_resolve_eval_policy_uri_requests_fresh_checkpoint_before_reading_latest_uri() -> None:
    checkpoint_calls: list[tuple[str, int]] = []

    context = SimpleNamespace(
        policy_assets=_make_policy_assets(learner0=PolicyAssetConfig(run="eval-test")),
        latest_policy_uris={"learner0": "file:///tmp/checkpoints/stale.zip"},
    )

    def _ensure_checkpoint_for_policy(policy_name: str, epoch: int) -> None:
        checkpoint_calls.append(("trainer_state", epoch))
        checkpoint_calls.append((policy_name, epoch))
        context.latest_policy_uris["learner0"] = "file:///tmp/checkpoints/fresh.zip"

    assert _resolve_eval_policy_uri(
        context=context,
        policy_name_override=None,
        epoch=48,
        evaluator_name="Evaluator",
        ensure_checkpoint_for_policy=_ensure_checkpoint_for_policy,
    ) == ("learner0", "file:///tmp/checkpoints/fresh.zip")
    assert checkpoint_calls == [("trainer_state", 48), ("learner0", 48)]
