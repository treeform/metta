from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from metta.common.util.fs import get_repo_root

_FULL_GIT_SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")


class TrainingCompatTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_path: str = Field(min_length=1)
    metric: str = Field(min_length=1)
    expected_min: float = Field(gt=0)
    topology: str = Field(min_length=1)
    notes: str | None = None


class TrainingCompatRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1)
    git_commit: str
    env_compat_version: str = Field(min_length=1)
    notes: str | None = None
    targets: dict[str, TrainingCompatTarget]

    @field_validator("git_commit")
    @classmethod
    def _validate_git_commit(cls, value: str) -> str:
        if not _FULL_GIT_SHA_PATTERN.fullmatch(value):
            raise ValueError("git_commit must be a full 40-character git SHA")
        return value


TRAINING_COMPAT_REGISTRY: dict[str, TrainingCompatRecord] = {
    "1.0": TrainingCompatRecord(
        version="1.0",
        git_commit="6c8f7369e6b6effe114db78d908649c18e8dfd08",
        env_compat_version="0.19",
        notes="Initial training compat baseline, seeded from the current stable SPS acceptance targets.",
        targets={
            "arena_basic_easy_shaped.train_100m": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_100m",
                metric="overview/sps",
                expected_min=15_000,
                topology="1xGPU",
                notes="Current single-GPU stable SPS floor.",
            ),
            "arena_basic_easy_shaped.train_2b": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_2b",
                metric="overview/sps",
                expected_min=52_000,
                topology="4xGPU",
                notes="Current multi-GPU stable SPS floor.",
            ),
        },
    ),
    "1.1": TrainingCompatRecord(
        version="1.1",
        git_commit="6ffbd507a3829ecd2b376219fcf803cf5892998e",
        env_compat_version="0.20",
        notes=(
            "Bump training compat after auxiliary-loss, evaluator-selection, and checkpoint-restore changes. "
            "Targets are inherited from 1.0 until the updated trainer path is re-audited."
        ),
        targets={
            "arena_basic_easy_shaped.train_100m": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_100m",
                metric="overview/sps",
                expected_min=15_000,
                topology="1xGPU",
                notes="Inherited single-GPU stable SPS floor pending re-audit.",
            ),
            "arena_basic_easy_shaped.train_2b": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_2b",
                metric="overview/sps",
                expected_min=52_000,
                topology="4xGPU",
                notes="Inherited multi-GPU stable SPS floor pending re-audit.",
            ),
        },
    ),
    "1.2": TrainingCompatRecord(
        version="1.2",
        git_commit="0d579b947081286d13af39090b8498fa725945df",
        env_compat_version="0.21",
        notes=(
            "Bump training compat after raising the default observation token budget to 300 and making token-budget "
            "overflow fail fast. SPS floors are inherited from 1.1 until the wider observation baseline is re-audited."
        ),
        targets={
            "arena_basic_easy_shaped.train_100m": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_100m",
                metric="overview/sps",
                expected_min=15_000,
                topology="1xGPU",
                notes="Inherited single-GPU stable SPS floor pending re-audit with the 300-token default.",
            ),
            "arena_basic_easy_shaped.train_2b": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_2b",
                metric="overview/sps",
                expected_min=52_000,
                topology="4xGPU",
                notes="Inherited multi-GPU stable SPS floor pending re-audit with the 300-token default.",
            ),
        },
    ),
    "1.3": TrainingCompatRecord(
        version="1.3",
        git_commit="36aec5028e18d65350464190d5d2561d56459fa8",
        env_compat_version="0.22",
        notes=(
            "Bump env compat for ResourceLimitsConfig.min→base field rename. "
            "Serialized configs now use 'base' instead of 'min'. No game semantics changed. "
            "SPS floors inherited from 1.2."
        ),
        targets={
            "arena_basic_easy_shaped.train_100m": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_100m",
                metric="overview/sps",
                expected_min=15_000,
                topology="1xGPU",
                notes="Inherited single-GPU stable SPS floor.",
            ),
            "arena_basic_easy_shaped.train_2b": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_2b",
                metric="overview/sps",
                expected_min=52_000,
                topology="4xGPU",
                notes="Inherited multi-GPU stable SPS floor.",
            ),
        },
    ),
    "1.4": TrainingCompatRecord(
        version="1.4",
        git_commit="f444610d85bf70b64d2939261fbb867fbfa8826a",
        env_compat_version="0.23",
        notes=(
            "Bump env compat for MachinaArenaConfig.compounds field addition. "
            "Serialized arena configs now include a 'compounds' field for multi-compound layouts. "
            "SPS floors inherited from 1.3."
        ),
        targets={
            "arena_basic_easy_shaped.train_100m": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_100m",
                metric="overview/sps",
                expected_min=15_000,
                topology="1xGPU",
                notes="Inherited single-GPU stable SPS floor.",
            ),
            "arena_basic_easy_shaped.train_2b": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_2b",
                metric="overview/sps",
                expected_min=52_000,
                topology="4xGPU",
                notes="Inherited multi-GPU stable SPS floor.",
            ),
        },
    ),
    "1.5": TrainingCompatRecord(
        version="1.5",
        git_commit="3a92a313e98ef70ca2b408e0b109b9b556eefd73",
        env_compat_version="0.24",
        notes=(
            "Bump env compat for the policy-server wire change that now preserves per-step policy infos across "
            "isolated episode-runner transport boundaries. SPS floors are inherited from 1.4."
        ),
        targets={
            "arena_basic_easy_shaped.train_100m": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_100m",
                metric="overview/sps",
                expected_min=15_000,
                topology="1xGPU",
                notes="Inherited single-GPU stable SPS floor.",
            ),
            "arena_basic_easy_shaped.train_2b": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_2b",
                metric="overview/sps",
                expected_min=52_000,
                topology="4xGPU",
                notes="Inherited multi-GPU stable SPS floor.",
            ),
        },
    ),
    "1.6": TrainingCompatRecord(
        version="1.6",
        git_commit="d05339f0fd9487bb20bf06f4e812d9cb24cb6d5d",
        env_compat_version="0.25",
        notes=(
            "Bump env compat for on_tick changed from dict[str, Handler] to AnyHandler | None, "
            "and on_use_handler dict API replaced with composable single-handler API. "
            "No game behavior changes. SPS floors inherited from 1.5."
        ),
        targets={
            "arena_basic_easy_shaped.train_100m": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_100m",
                metric="overview/sps",
                expected_min=15_000,
                topology="1xGPU",
                notes="Inherited single-GPU stable SPS floor.",
            ),
            "arena_basic_easy_shaped.train_2b": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_2b",
                metric="overview/sps",
                expected_min=52_000,
                topology="4xGPU",
                notes="Inherited multi-GPU stable SPS floor.",
            ),
        },
    ),
    "1.7": TrainingCompatRecord(
        version="1.7",
        git_commit="4cee7ba232cc8910d7b295ad2ff05ce4a7ea053c",
        env_compat_version="0.26",
        notes=(
            "Bump env compat for cogsguard module rename: serialized discriminators now use "
            "'cogsguard.*' instead of 'cogames.games.cogs_vs_clips.*'. No training behavior change. "
            "SPS floors inherited from 1.6."
        ),
        targets={
            "arena_basic_easy_shaped.train_100m": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_100m",
                metric="overview/sps",
                expected_min=15_000,
                topology="1xGPU",
                notes="Inherited single-GPU stable SPS floor.",
            ),
            "arena_basic_easy_shaped.train_2b": TrainingCompatTarget(
                tool_path="recipes.prod.arena_basic_easy_shaped.train_2b",
                metric="overview/sps",
                expected_min=52_000,
                topology="4xGPU",
                notes="Inherited multi-GPU stable SPS floor.",
            ),
        },
    ),
}


def get_training_compat_version() -> str:
    return (get_repo_root() / "TRAINING_COMPAT_VERSION").read_text().strip()


def list_training_compat_versions() -> list[str]:
    return sorted(TRAINING_COMPAT_REGISTRY)


def get_training_compat_record(version: str | None = None) -> TrainingCompatRecord:
    resolved_version = version or get_training_compat_version()
    if not resolved_version:
        raise ValueError("TRAINING_COMPAT_VERSION is empty")
    try:
        return TRAINING_COMPAT_REGISTRY[resolved_version]
    except KeyError as exc:
        available = ", ".join(list_training_compat_versions())
        raise ValueError(f"Unknown training compat version '{resolved_version}'. Available: {available}") from exc


def get_training_compat_target(stable_check_name: str, version: str | None = None) -> TrainingCompatTarget:
    record = get_training_compat_record(version)
    try:
        return record.targets[stable_check_name]
    except KeyError as exc:
        available = ", ".join(sorted(record.targets))
        raise ValueError(
            f"Unknown training compat target '{stable_check_name}' for version {record.version}. Available: {available}"
        ) from exc


def format_training_compat_metric_label(stable_check_name: str, version: str | None = None) -> str:
    record = get_training_compat_record(version)
    target = get_training_compat_target(stable_check_name, version=record.version)
    return (
        f"{target.metric} [{stable_check_name}; training compat {record.version}; "
        f"commit {record.git_commit[:12]}; env compat {record.env_compat_version}; "
        f"expected >= {target.expected_min:g}]"
    )
