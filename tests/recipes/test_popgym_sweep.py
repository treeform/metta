from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace


def _load_popgym_sweep_module():
    script_path = Path(__file__).resolve().parents[2] / "recipes" / "external" / "popgym_sweep.py"
    spec = importlib.util.spec_from_file_location("recipes.external.popgym_sweep", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_recipe_kwargs_cover_wrapped_popgym_families() -> None:
    module = _load_popgym_sweep_module()

    assert module._recipe_kwargs_for_env("popgym-BattleshipEasy-v0") == {
        "env_id": "popgym-BattleshipEasy-v0",
        "previous_action": True,
        "discrete_action": True,
    }
    assert module._recipe_kwargs_for_env("popgym-CountRecallEasy-v0") == {
        "env_id": "popgym-CountRecallEasy-v0",
        "count_recall_fix_action_space": True,
        "count_recall_error_clamp": 4.0,
    }
    assert module._recipe_kwargs_for_env("popgym-MineSweeperEasy-v0") == {
        "env_id": "popgym-MineSweeperEasy-v0",
        "discrete_action": True,
    }


def test_sweep_and_train_wandb_configs_are_grouped_correctly() -> None:
    module = _load_popgym_sweep_module()

    sweep_cfg = module._make_sweep_wandb_config("local.popgym_sweep.test", Path("/tmp/popgym-sweep"), enabled=True)
    assert sweep_cfg.run_id == "local.popgym_sweep.test"
    assert sweep_cfg.group == "local.popgym_sweep.test"
    assert sweep_cfg.job_type == "popgym_sweep"
    assert sweep_cfg.data_dir == "/tmp/popgym-sweep"

    train_cfg = module._make_train_wandb_config(
        "local.popgym_sweep.test",
        "local.popgym_sweep.test.CountRecallEasy",
        "popgym-CountRecallEasy-v0",
        enabled=True,
    )
    assert train_cfg.run_id == "local.popgym_sweep.test.CountRecallEasy"
    assert train_cfg.group == "local.popgym_sweep.test"
    assert train_cfg.job_type == "popgym_train"
    assert "CountRecall" in train_cfg.tags
    assert "Easy" in train_cfg.tags


def test_build_summary_aggregates_supported_results() -> None:
    module = _load_popgym_sweep_module()

    results = [
        module.PopgymSweepResult(
            status="ok",
            env_id="popgym-CountRecallEasy-v0",
            train_wall_sec=10.0,
            train_wall_sps=100.0,
            return_delta=0.25,
            length_delta=0.0,
        ),
        module.PopgymSweepResult(
            status="ok",
            env_id="popgym-CountRecallMedium-v0",
            train_wall_sec=14.0,
            train_wall_sps=80.0,
            return_delta=-0.05,
            length_delta=2.0,
        ),
        module.PopgymSweepResult(
            status="unsupported",
            env_id="popgym-PositionOnlyPendulumEasy-v0",
            reason="unsupported action space Box in current external trainer",
        ),
        module.PopgymSweepResult(
            status="failed",
            env_id="popgym-BattleshipEasy-v0",
            returncode=1,
        ),
    ]

    summary = module._build_summary(results)

    assert summary.total_envs == 4
    assert summary.ok_envs == 2
    assert summary.unsupported_envs == 1
    assert summary.failed_envs == 1
    assert summary.total_train_wall_sec == 24.0
    assert summary.mean_train_wall_sec == 12.0
    assert summary.mean_train_wall_sps == 90.0
    assert summary.mean_return_delta == 0.1
    assert summary.mean_length_delta == 1.0
    assert summary.positive_return_delta_envs == 1
    assert summary.negative_return_delta_envs == 1
    assert summary.family_mean_return_delta["CountRecall"] == 0.1
    assert summary.difficulty_mean_return_delta["Easy"] == 0.25
    assert summary.difficulty_mean_return_delta["Medium"] == -0.05
    assert summary.top_return_delta_envs["popgym-CountRecallEasy-v0"] == 0.25
    assert summary.bottom_return_delta_envs["popgym-CountRecallMedium-v0"] == -0.05


def test_resolve_rollout_budget_respects_paper_budget_floor() -> None:
    module = _load_popgym_sweep_module()

    target_epochs, target_timesteps = module._resolve_rollout_budget(
        requested_total_timesteps=15_000_000,
        min_epochs=50,
        batch_size=16_384,
        update_epochs=1,
    )

    assert target_epochs == 916
    assert target_timesteps == 15_007_744


def test_list_popgym_env_ids_uses_first_party_registry() -> None:
    module = _load_popgym_sweep_module()

    env_ids = module._list_popgym_env_ids()

    assert "popgym-CountRecallEasy-v0" in env_ids
    assert "popgym-PositionOnlyPendulumEasy-v0" in env_ids


def test_select_env_ids_supports_round_robin_sharding() -> None:
    module = _load_popgym_sweep_module()

    env_ids = [f"popgym-Test{i}-v0" for i in range(7)]

    assert module._select_env_ids(env_ids, env_slice_count=1, env_slice_index=0) == env_ids
    assert module._select_env_ids(env_ids, env_slice_count=3, env_slice_index=0) == [
        "popgym-Test0-v0",
        "popgym-Test3-v0",
        "popgym-Test6-v0",
    ]
    assert module._select_env_ids(env_ids, env_slice_count=3, env_slice_index=1) == [
        "popgym-Test1-v0",
        "popgym-Test4-v0",
    ]
    assert module._select_env_ids(env_ids, env_slice_count=3, env_slice_index=2) == [
        "popgym-Test2-v0",
        "popgym-Test5-v0",
    ]


def test_unsupported_reason_marks_continuous_popgym_envs() -> None:
    module = _load_popgym_sweep_module()

    assert module._unsupported_reason("popgym-PositionOnlyPendulumEasy-v0") == (
        "unsupported action space Box in current external trainer"
    )
    assert module._unsupported_reason("popgym-CountRecallEasy-v0") is None


def test_load_recipe_module_supports_cognitive_substrate() -> None:
    module = _load_popgym_sweep_module()

    recipe_module = module._load_recipe_module("recipes.experiment.cognitive_substrate_popgym")

    assert recipe_module.__name__ == "recipes.experiment.cognitive_substrate_popgym"
    assert callable(recipe_module.train)


def test_run_sh_training_command_uses_selected_recipe_module() -> None:
    module = _load_popgym_sweep_module()

    command = module._run_sh_training_command(
        env_id="popgym-CountRecallEasy-v0",
        run_name="local.popgym_sweep.test.CountRecallEasy",
        target_epochs=10,
        target_timesteps=1000,
        device="cuda:0",
        policy_architecture=None,
        train_wandb=False,
        master_port=12600,
        num_gpus=8,
        recipe_module="recipes.experiment.cognitive_substrate_popgym",
    )

    assert command[0] == "./devops/run.sh"
    assert command[1] == "recipes.experiment.cognitive_substrate_popgym.train"


def test_run_sh_training_command_forwards_policy_architecture_when_supported() -> None:
    module = _load_popgym_sweep_module()

    command = module._run_sh_training_command(
        env_id="popgym-CountRecallEasy-v0",
        run_name="local.popgym_sweep.test.CountRecallEasy",
        target_epochs=50,
        target_timesteps=15_007_744,
        device="cuda",
        policy_architecture="fabric",
        train_wandb=False,
        master_port=12600,
        num_gpus=8,
        recipe_module="recipes.external.popgym",
    )

    assert "policy_architecture=fabric" in command


def test_single_env_command_forwards_policy_architecture_flag() -> None:
    module = _load_popgym_sweep_module()

    args = SimpleNamespace(
        episodes=16,
        seed_base=10_000,
        min_epochs=50,
        total_timesteps=15_000_000,
        device="cuda",
        policy_architecture="fabric",
        recipe_module="recipes.external.popgym",
        launcher="run_sh",
        num_gpus=8,
        master_port_base=12600,
        train_wandb=False,
    )
    command = module._single_env_command(
        script_path=Path("/tmp/popgym_sweep.py"),
        sweep_run="local.popgym_sweep.test",
        output_path=Path("/tmp/out.json"),
        env_id="popgym-CountRecallEasy-v0",
        args=args,
    )

    policy_arch_idx = command.index("--policy-architecture")
    assert command[policy_arch_idx + 1] == "fabric"


def test_single_env_command_omits_policy_architecture_when_unset() -> None:
    module = _load_popgym_sweep_module()

    args = SimpleNamespace(
        episodes=16,
        seed_base=10_000,
        min_epochs=50,
        total_timesteps=15_000_000,
        device="cuda",
        policy_architecture=None,
        recipe_module="recipes.external.popgym",
        launcher="run_sh",
        num_gpus=8,
        master_port_base=12600,
        train_wandb=False,
    )
    command = module._single_env_command(
        script_path=Path("/tmp/popgym_sweep.py"),
        sweep_run="local.popgym_sweep.test",
        output_path=Path("/tmp/out.json"),
        env_id="popgym-CountRecallEasy-v0",
        args=args,
    )

    assert "--policy-architecture" not in command
