"""Policy evaluation management."""

from __future__ import annotations

import hashlib
import logging
import os
import uuid
from typing import Any, Callable, Optional

import numpy as np
import torch
from pydantic import Field
from tensordict import TensorDict

from metta.agent.policy import Policy
from metta.agent.utils import ensure_sequence_metadata
from metta.app_backend.clients.stats_client import StatsClient
from metta.common.util.git_helpers import GitError, get_task_commit_hash
from metta.common.util.git_repo import REPO_SLUG
from metta.common.util.heartbeat import record_heartbeat
from metta.common.wandb.context import WandbRun
from metta.rl.curriculum import Curriculum
from metta.rl.external import ExternalEnvironmentConfig, make_external_env
from metta.rl.policy_assets import policy_asset_checkpoint_namespace
from metta.rl.training import TrainerComponent
from metta.rl.utils import should_run
from metta.rl.wandb import POLICY_EVALUATOR_EPOCH_METRIC, POLICY_EVALUATOR_STEP_METRIC
from metta.sim.handle_results import render_eval_summary
from metta.sim.simulate_and_record import ObservatoryWriter, WandbWriter, simulate_and_record
from metta.sim.simulation_config import SimulationConfig
from metta.tools.utils.auto_config import auto_replay_dir
from mettagrid.base_config import Config
from mettagrid.policy.loader import initialize_or_load_policy
from mettagrid.policy.policy import PolicySpec
from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri, resolve_uri

logger = logging.getLogger(__name__)
POLICY_NAME_MAX_LENGTH = 64


class EvaluatorConfig(Config):
    """Configuration for evaluation."""

    epoch_interval: int = 100  # 0 to disable
    evaluate_local: bool = Field(
        default_factory=lambda: os.getenv("SKYPILOT_TASK_ID") is None,
        description="Run evals locally. Defaults to True locally, False on SkyPilot.",
    )
    num_training_tasks: int = 2
    num_external_episodes: int = Field(
        default=2,
        ge=1,
        description="Number of episodic rollouts to run when evaluating external environments locally.",
    )
    parallel_evals: int = Field(
        default=9,
        description="Max number of simulations to run in parallel during eval; set to 1 to keep sequential",
        ge=1,
    )
    simulations: list[SimulationConfig] = Field(default_factory=list)
    training_replay_envs: list[SimulationConfig] = Field(
        default_factory=list,
        description=(
            "Optional explicit simulation configs to use when recording training replays. "
            "When provided, these override the default behaviour of sampling num_training_tasks "
            "from the active curriculum."
        ),
    )
    replay_dir: Optional[str] = None
    skip_git_check: bool = Field(default=False)
    git_hash: str | None = Field(default=None)
    verbose: bool = Field(default=False)
    allow_eval_without_stats: bool = Field(
        default=False,
        description="Allow evaluations to run without stats infrastructure (useful for local development/testing)",
    )
    policy_name: str | None = Field(
        default=None,
        description="If set, evaluate this policy from the latest checkpoints produced during training.",
    )


class NoOpEvaluator(TrainerComponent):
    """No-op evaluator for when evaluation is disabled."""

    def on_epoch_end(self, epoch: int) -> None:  # type: ignore[override]
        pass

    def get_latest_payload(self) -> dict[str, float] | None:
        return None


def _resolve_eval_policy_uri(
    *,
    context: Any,
    policy_name_override: str | None,
    epoch: int,
    evaluator_name: str,
    ensure_checkpoint_for_policy: Callable[[str, int], None] | None = None,
) -> tuple[str, str] | None:
    trainable_policy_names = [
        name for name, cfg in context.policy_assets.configs.items() if cfg.trainable and cfg.optimizer is not None
    ]
    if not trainable_policy_names:
        logger.warning("%s: skipping epoch %s because no trainable policies are available", evaluator_name, epoch)
        return None

    policy_name = policy_name_override
    if policy_name is not None:
        if policy_name not in trainable_policy_names:
            logger.warning(
                "%s: skipping epoch %s because policy_name=%s is not trainable. Trainable policies: %s",
                evaluator_name,
                epoch,
                policy_name,
                trainable_policy_names,
            )
            return None
    else:
        if len(trainable_policy_names) != 1:
            logger.warning(
                "%s: skipping epoch %s because multiple trainable policies are available: %s",
                evaluator_name,
                epoch,
                trainable_policy_names,
            )
            return None
        policy_name = trainable_policy_names[0]

    if ensure_checkpoint_for_policy is not None:
        ensure_checkpoint_for_policy(policy_name, epoch)

    policy_uri = context.latest_policy_uris[policy_name]
    if not policy_uri:
        logger.warning(
            "%s: skipping epoch %s because no checkpoint is available for policy %s",
            evaluator_name,
            epoch,
            policy_name,
        )
        return None

    return policy_name, policy_uri


class Evaluator(TrainerComponent):
    """Manages policy evaluation."""

    def __init__(
        self,
        config: EvaluatorConfig,
        device: torch.device,
        seed: int,
        run_name: str,
        stats_client: Optional[StatsClient] = None,
        wandb_run: Optional[WandbRun] = None,
        ensure_checkpoint_for_policy: Callable[[str, int], None] | None = None,
    ):
        super().__init__()
        self._master_only = True
        self._config = config
        self._device = device
        self._seed = seed
        self._run_name = run_name
        self._stats_client = stats_client
        self._wandb_run = wandb_run
        self._ensure_checkpoint_for_policy = ensure_checkpoint_for_policy
        self._prev_epoch_for_evaluation: Optional[int] = None

        self._replay_dir = config.replay_dir or auto_replay_dir()

        self._git_hash = config.git_hash
        if not self._git_hash:
            try:
                self._git_hash = get_task_commit_hash(
                    target_repo=REPO_SLUG,
                    skip_git_check=config.skip_git_check,
                )
            except GitError as e:
                raise GitError(f"{e}\n\nYou can skip this check with evaluator.skip_git_check=true") from e

    def should_evaluate(self, epoch: int) -> bool:
        interval = self._config.epoch_interval
        if interval <= 0:
            return False
        should_evaluate = should_run(epoch, interval, previous=self._prev_epoch_for_evaluation)
        self._prev_epoch_for_evaluation = epoch
        return should_evaluate

    def _create_policy_version(
        self,
        *,
        stats_client: StatsClient,
        policy_name: str,
        policy_spec: PolicySpec,
        policy_uri: str,
        epoch: int,
        agent_step: int,
    ) -> uuid.UUID:
        """Create a policy version in Observatory."""

        # Create policy version
        parsed = resolve_uri(policy_uri)
        policy_asset = self.context.policy_assets.get_config(policy_name)
        policy_name_source = policy_asset_checkpoint_namespace(policy_asset)
        if (
            policy_asset.run is None
            and sum(cfg.trainable and cfg.optimizer is not None for cfg in self.context.policy_assets.configs.values())
            == 1
        ):
            policy_name_source = self._run_name
        observatory_name = policy_name_source.replace(":", "_")
        if observatory_name != policy_name_source or len(policy_name_source) > POLICY_NAME_MAX_LENGTH:
            digest = hashlib.sha1(policy_name_source.encode("utf-8")).hexdigest()[:8]
            prefix_length = max(1, POLICY_NAME_MAX_LENGTH - len(digest) - 1)
            observatory_name = f"{observatory_name[:prefix_length]}-{digest}"
        policy_version_id = stats_client.create_policy_version(
            policy_id=stats_client.create_policy(
                name=observatory_name,
                attributes={},
                is_system_policy=False,
            ).id,
            git_hash=self._git_hash,
            policy_spec=policy_spec.model_dump(mode="json"),
            attributes={"epoch": epoch, "agent_step": agent_step},
            s3_path=parsed.canonical if parsed.scheme == "s3" else None,
        )

        return policy_version_id.id

    def evaluate(
        self,
        policy_name: str,
        policy_uri: Optional[str],
        curriculum: Any,
        epoch: int,
        agent_step: int,
    ) -> None:
        if not policy_uri:
            logger.warning("No policy URI available for evaluation")
            return

        # Build simulation configurations
        sims = self._build_simulations(curriculum)
        sim_run_configs = [sim.to_simulation_run_config() for sim in sims]

        policy_spec = policy_spec_from_uri(policy_uri, device=str(self._device))
        policy_version_id: uuid.UUID | None = None
        if self._stats_client:
            policy_version_id = self._create_policy_version(
                stats_client=self._stats_client,
                policy_name=policy_name,
                policy_spec=policy_spec,
                policy_uri=policy_uri,
                epoch=epoch,
                agent_step=agent_step,
            )

        # Local evaluation
        if self._config.evaluate_local:
            logger.info(f"Evaluating policy locally from {policy_uri}")

            observatory_writer = None
            if self._stats_client and policy_version_id:
                policy_version_id_str = str(policy_version_id)
                observatory_writer = ObservatoryWriter(
                    stats_client=self._stats_client,
                    policy_version_ids=[policy_version_id_str],
                    primary_policy_version_id=policy_version_id_str,
                )

            wandb_writer = None
            if self._wandb_run:
                wandb_writer = WandbWriter(
                    wandb_run=self._wandb_run,
                    epoch=epoch,
                    agent_step=agent_step,
                )

            def on_progress(msg: str) -> None:
                logger.info(msg)
                record_heartbeat()

            rollout_results = simulate_and_record(
                policy_uris=[policy_uri],
                simulations=sim_run_configs,
                replay_dir=self._replay_dir,
                seed=self._seed,
                max_workers=self._config.parallel_evals,
                observatory_writer=observatory_writer,
                wandb_writer=wandb_writer,
                on_progress=on_progress,
            )
            render_eval_summary(
                rollout_results,
                policy_names=[(policy_spec.init_kwargs or {}).get("display_name") or policy_spec.name],
                verbose=self._config.verbose,
            )

    def _build_simulations(self, curriculum: Curriculum) -> list[SimulationConfig]:
        sims = []

        # Add training task evaluations
        if self._config.training_replay_envs:
            for idx, sim_cfg in enumerate(self._config.training_replay_envs):
                # Clone to avoid mutating caller-provided instances
                sim_copy = sim_cfg.model_copy(deep=True)
                # Ensure required identifiers are populated
                if not getattr(sim_copy, "suite", None):
                    sim_copy.suite = "training"
                if not getattr(sim_copy, "name", None):
                    sim_copy.name = f"train_task_{idx}"
                sims.append(sim_copy)
        else:
            for i in range(self._config.num_training_tasks):
                sims.append(
                    SimulationConfig(
                        suite="training",
                        name=f"train_task_{i}",
                        env=curriculum.get_task().config.model_copy(deep=True),
                    )
                )

        # Add configured simulations
        sims.extend(self._config.simulations)

        return sims

    def on_epoch_end(self, epoch: int) -> None:
        if not self.should_evaluate(epoch):
            return

        resolved = _resolve_eval_policy_uri(
            context=self.context,
            policy_name_override=self._config.policy_name,
            epoch=epoch,
            evaluator_name="Evaluator",
            ensure_checkpoint_for_policy=self._ensure_checkpoint_for_policy,
        )
        if resolved is None:
            return
        policy_name, policy_uri = resolved

        curriculum: Curriculum | None = getattr(self.context.env, "_curriculum", None)
        if curriculum is None:
            logger.warning("Evaluator: curriculum unavailable; skipping evaluation")
            return

        self.evaluate(
            policy_name=policy_name,
            policy_uri=policy_uri,
            curriculum=curriculum,
            epoch=epoch,
            agent_step=self.context.agent_step,
        )


class ExternalEvaluator(TrainerComponent):
    """Local episodic evaluator for external Gymnasium and PettingZoo environments."""

    def __init__(
        self,
        config: EvaluatorConfig,
        env_config: ExternalEnvironmentConfig,
        policy_env_info,
        device: torch.device,
        seed: int,
        wandb_run: WandbRun | None = None,
        ensure_checkpoint_for_policy: Callable[[str, int], None] | None = None,
    ) -> None:
        super().__init__(epoch_interval=config.epoch_interval)
        self._config = config
        self._env_config = env_config
        self._policy_env_info = policy_env_info
        self._device = device
        self._seed = seed
        self._wandb_run = wandb_run
        self._ensure_checkpoint_for_policy = ensure_checkpoint_for_policy
        self._prev_epoch_for_evaluation: Optional[int] = None
        self._latest_payload: dict[str, float] | None = None

    def register(self, context) -> None:  # type: ignore[override]
        super().register(context)
        context.evaluator = self

    def get_latest_payload(self) -> dict[str, float] | None:
        if self._latest_payload is None:
            return None
        return self._latest_payload.copy()

    def should_evaluate(self, epoch: int) -> bool:
        interval = self._config.epoch_interval
        if interval <= 0:
            return False
        should_evaluate = should_run(epoch, interval, previous=self._prev_epoch_for_evaluation)
        self._prev_epoch_for_evaluation = epoch
        return should_evaluate

    def on_epoch_end(self, epoch: int) -> None:
        if not self.should_evaluate(epoch):
            return
        if not self._config.evaluate_local:
            logger.warning("ExternalEvaluator: remote evaluation is not implemented; skipping epoch %s", epoch)
            return

        resolved = _resolve_eval_policy_uri(
            context=self.context,
            policy_name_override=self._config.policy_name,
            epoch=epoch,
            evaluator_name="ExternalEvaluator",
            ensure_checkpoint_for_policy=self._ensure_checkpoint_for_policy,
        )
        if resolved is None:
            return
        _policy_name, policy_uri = resolved

        policy_spec = policy_spec_from_uri(policy_uri, device=str(self._device))
        policy = initialize_or_load_policy(
            self._policy_env_info,
            policy_spec,
            device_override=str(self._device),
        )
        if not isinstance(policy, Policy):
            raise TypeError(
                f"External evaluation requires a trainable Metta policy checkpoint, got {type(policy).__name__}"
            )
        policy.eval()

        returns: list[float] = []
        lengths: list[int] = []
        for episode_idx in range(self._config.num_external_episodes):
            episode_return, episode_length = self._run_episode(policy, episode_seed=self._seed + epoch + episode_idx)
            returns.append(episode_return)
            lengths.append(episode_length)

        payload = {
            POLICY_EVALUATOR_STEP_METRIC: float(self.context.agent_step),
            POLICY_EVALUATOR_EPOCH_METRIC: float(epoch),
            "evaluator/external_return_mean": float(np.mean(returns)),
            "evaluator/external_return_std": float(np.std(returns)),
            "evaluator/external_length_mean": float(np.mean(lengths)),
        }
        logger.info(
            "External evaluation epoch=%s return_mean=%.3f return_std=%.3f length_mean=%.1f",
            epoch,
            payload["evaluator/external_return_mean"],
            payload["evaluator/external_return_std"],
            payload["evaluator/external_length_mean"],
        )
        self._latest_payload = payload.copy()
        if self._wandb_run:
            self._wandb_run.log(payload, step=self.context.agent_step)

    def _run_episode(self, policy: Policy, *, episode_seed: int) -> tuple[float, int]:
        env = make_external_env(self._env_config)
        try:
            policy.reset()
            policy.reset_memory()

            if self._env_config.api == "native_puffer":
                observations, _infos = env.reset(seed=episode_seed)
                dones = np.zeros(observations.shape[:1], dtype=np.float32)
                truncateds = np.zeros(observations.shape[:1], dtype=np.float32)
                episode_return = 0.0
                episode_length = 0

                while not (dones.any() or truncateds.any()):
                    action = self._compute_actions(
                        policy,
                        observations=observations,
                        dones=dones,
                        truncateds=truncateds,
                        t_in_row=episode_length,
                    )
                    observations, rewards, terminals, truncations, _infos = env.step(action)
                    episode_return += float(np.mean(rewards))
                    episode_length += 1
                    dones = terminals.astype(np.float32, copy=False)
                    truncateds = truncations.astype(np.float32, copy=False)

                return episode_return, episode_length

            if self._env_config.api == "gymnasium":
                observation, _info = env.reset(seed=episode_seed)
                done = False
                truncated = False
                episode_return = 0.0
                episode_length = 0

                while not (done or truncated):
                    action = int(
                        self._compute_actions(
                            policy,
                            observations=np.expand_dims(observation, axis=0),
                            dones=np.asarray([done], dtype=np.float32),
                            truncateds=np.asarray([truncated], dtype=np.float32),
                            t_in_row=episode_length,
                        )[0]
                    )
                    observation, reward, done, truncated, _info = env.step(action)
                    episode_return += float(reward)
                    episode_length += 1

                return episode_return, episode_length

            observations, _infos = env.reset(seed=episode_seed)
            possible_agents = list(env.possible_agents)
            terminations = {agent: False for agent in possible_agents}
            truncations = {agent: False for agent in possible_agents}
            episode_return = 0.0
            episode_length = 0

            while env.agents:
                action_values = self._compute_actions(
                    policy,
                    observations=np.stack([observations[agent] for agent in possible_agents], axis=0),
                    dones=np.asarray([terminations[agent] for agent in possible_agents], dtype=np.float32),
                    truncateds=np.asarray([truncations[agent] for agent in possible_agents], dtype=np.float32),
                    t_in_row=episode_length,
                )
                actions = {agent: int(action_values[idx]) for idx, agent in enumerate(possible_agents)}
                observations, rewards, terminations, truncations, _infos = env.step(actions)
                episode_return += float(np.mean(list(rewards.values())))
                episode_length += 1
                if not env.agents:
                    break

            return episode_return, episode_length
        finally:
            env.close()

    def _compute_actions(
        self,
        policy: Policy,
        *,
        observations: np.ndarray,
        dones: np.ndarray,
        truncateds: np.ndarray,
        t_in_row: int,
    ) -> np.ndarray:
        batch_size = int(observations.shape[0])
        device = policy.device
        td = TensorDict(
            {
                "env_obs": torch.as_tensor(observations, device=device),
                "dones": torch.as_tensor(dones, dtype=torch.float32, device=device),
                "truncateds": torch.as_tensor(truncateds, dtype=torch.float32, device=device),
                "agent_slot_ids": torch.arange(batch_size, dtype=torch.long, device=device).unsqueeze(1),
                "row_id": torch.arange(batch_size, dtype=torch.long, device=device),
                "t_in_row": torch.full((batch_size,), t_in_row, dtype=torch.long, device=device),
            },
            batch_size=[batch_size],
        )
        ensure_sequence_metadata(td, batch_size=batch_size, time_steps=1)
        with torch.no_grad():
            policy.forward(td)
        return td["actions"].detach().to(device="cpu", dtype=torch.long).numpy()
