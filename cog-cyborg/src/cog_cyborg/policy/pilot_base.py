from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from cogas_agents.policy.scripted_agent.slanky.policy import (
    SlankyAgentPolicy,
    build_slanky_config,
)
from cog_cyborg.sdk_compat import (
    LogRecord,
    MacroDirective,
    MettagridState,
    ReviewRequest,
)
from cog_cyborg.policy import helpers as _h
from cog_cyborg.policy.semantic_cog import (
    MettagridSemanticPolicy,
    SemanticCogAgentPolicy,
    SharedWorldModel,
    _COGSGUARD_SURFACE,
)
from cog_cyborg.runtime.artifacts import resolve_debug_artifact_root
from cog_cyborg.runtime.pilot_runtime_common import (
    DEFAULT_GOAL,
    DEFAULT_MAX_TOKENS,
    DEFAULT_TEMPERATURE,
    PilotSession,
    SharedPilotContext,
    build_pilot_artifact_store,
    build_pilot_memory_store,
    coerce_bool_arg,
)
from cog_cyborg.runtime.starter_policy import (
    STARTER_POLICY_NAME,
    slanky_starter_policy_source,
)
from mettagrid.policy.policy import AgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

__all__ = [
    "CogletPolicy",
    "CyborgCogPolicy",
]

_ELEMENTS = ("carbon", "oxygen", "germanium", "silicon")
_OSCILLATION_HISTORY_STEPS = 6
_RUNTIME_OBSERVATION_WINDOW = 12
_OSCILLATION_REVIEW_COOLDOWN_STEPS = 24
_TARGET_FIXATION_HISTORY_STEPS = 10
_TARGET_FIXATION_REVIEW_MIN_STEP = 24
_TARGET_FIXATION_REVIEW_COOLDOWN_STEPS = 96
_BIAS_MISMATCH_HISTORY_STEPS = 8
_BIAS_MISMATCH_REVIEW_MIN_STEP = 24
_BIAS_MISMATCH_REVIEW_COOLDOWN_STEPS = 96
_STAGNATION_HISTORY_STEPS = 12
_STAGNATION_REVIEW_MIN_STEP = 96
_STAGNATION_REVIEW_COOLDOWN_STEPS = 192
_BOOTSTRAP_STAGNATION_HISTORY_STEPS = 12
_BOOTSTRAP_STAGNATION_REVIEW_MIN_STEP = 160
_BOOTSTRAP_STAGNATION_REVIEW_COOLDOWN_STEPS = 192
_PRESSURE_STAGNATION_HISTORY_STEPS = 12
_PRESSURE_STAGNATION_REVIEW_MIN_STEP = 220
_PRESSURE_STAGNATION_REVIEW_COOLDOWN_STEPS = 96
_STARTER_REVIEW_RETRY_COOLDOWN_STEPS = 96
_POST_REWRITE_RUNTIME_REVIEW_QUIET_STEPS = 96
_HIGH_CHURN_POST_REWRITE_RUNTIME_REVIEW_QUIET_STEPS = 128
_HIGH_CHURN_GLOBAL_STAGNATION_MIN_GENERATION_COUNT = 6
_SLANKY_GOAL_MARKERS = (
    ("AlignJunction", "align_junction", "junction"),
    ("ScrambleJunction", "scramble_junction", "junction"),
    ("DepositCargo", "deposit_resources", "depot"),
    ("GetHearts", "acquire_heart", "hub"),
    ("GetMinerGear", "get_miner_gear", "miner_station"),
    ("GetAlignerGear", "get_aligner_gear", "aligner_station"),
    ("GetScramblerGear", "get_scrambler_gear", "scrambler_station"),
    ("GetScoutGear", "get_scout_gear", "scout_station"),
    ("Explore", "explore", ""),
)


@dataclass(slots=True)
class _RuntimeObservation:
    step: int
    position: tuple[int, int]
    subtask: str
    target_position: str
    target_kind: str
    objective: str
    directive_resource_bias: str
    heart: int


def _slanky_goal_summary(
    goal: str, mining_resource: str, target_position: str
) -> tuple[str, str]:
    if mining_resource:
        target_kind = f"{mining_resource}_extractor" if target_position else ""
        return f"mine_{mining_resource}", target_kind
    for marker, subtask, target_kind in _SLANKY_GOAL_MARKERS:
        if marker in goal:
            return subtask, target_kind if target_position else ""
    return goal or STARTER_POLICY_NAME, ""


class CogletPolicy(SemanticCogAgentPolicy):
    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        *,
        agent_id: int,
        world_model: SharedWorldModel,
        shared_claims: dict[tuple[int, int], tuple[int, int]],
        shared_junctions: dict[tuple[int, int], tuple[str | None, int]],
        pilot_session: PilotSession,
        slanky_agent_policy: SlankyAgentPolicy,
        starter_review_step: int,
    ) -> None:
        super().__init__(
            policy_env_info,
            agent_id=agent_id,
            world_model=world_model,
            shared_claims=shared_claims,
            shared_junctions=shared_junctions,
        )
        self._pilot_session = pilot_session
        self._slanky_agent_policy = slanky_agent_policy
        self._starter_review_step = starter_review_step
        self._memory = build_pilot_memory_store(pilot_session.artifact_store)
        self._recent_runtime_observations: deque[_RuntimeObservation] = deque(
            maxlen=_RUNTIME_OBSERVATION_WINDOW
        )
        self._runtime_review_steps: dict[str, int] = {}
        self._runtime_observation_generation_count = pilot_session.generation_count
        self._runtime_observation_seeded_starter_policy = (
            self._using_seeded_starter_policy()
        )

    @property
    def infos(self) -> dict[str, Any]:
        visible: dict[str, Any] = {}
        if self._infos:
            visible = {
                "pilot_low_level_policy": STARTER_POLICY_NAME,
                "role": self._infos["role"],
                "goal": self._infos["goal"],
                "subtask": self._infos["subtask"],
                "phase": self._infos["phase"],
            }
            if self._infos["target_kind"]:
                visible["target_kind"] = self._infos["target_kind"]
            if self._infos["target_position"]:
                visible["target_position"] = self._infos["target_position"]
            if self._infos["mining"]:
                visible["mining"] = self._infos["mining"]
        transcript_tail = self._pilot_session.monologue_transcript_tail()
        if transcript_tail:
            visible["__monologue_transcript_tail"] = transcript_tail
        return visible

    def step(self, obs) -> Any:
        next_step = self._step_index + 1
        state = _COGSGUARD_SURFACE.build_state_with_events(
            obs,
            policy_env_info=self.policy_env_info,
            step=next_step,
            previous_state=self._previous_state,
        )
        directive = self._sanitize_macro_directive(
            self._pilot_session.directive_for_state(state, memory=self._memory)
        )
        action = self._step_with_low_level_base(
            obs=obs, state=state, directive=directive
        )
        self._maybe_schedule_runtime_review()
        return action

    def reset(self, simulation=None) -> None:
        super().reset(simulation=simulation)
        self._memory = build_pilot_memory_store(self._pilot_session.artifact_store)
        self._recent_runtime_observations.clear()
        self._runtime_review_steps.clear()
        self._runtime_observation_generation_count = (
            self._pilot_session.generation_count
        )
        self._runtime_observation_seeded_starter_policy = (
            self._using_seeded_starter_policy()
        )
        self._slanky_agent_policy.reset(simulation=simulation)

    def _step_with_low_level_base(
        self, *, obs, state: MettagridState, directive: MacroDirective
    ) -> Any:
        self._step_index = self._step_index + 1 if state.step is None else state.step
        self._memory.append_semantic_events(
            state.recent_events,
            game=state.game,
            role_context=state.self_state.role,
            tags=[state.self_state.role or "unknown"],
        )
        self._world_model.update(state)
        self._update_shared_junctions(state)
        self._world_model.prune_missing_extractors(
            current_position=_h.absolute_position(state),
            visible_entities=state.visible_entities,
            obs_width=self.policy_env_info.obs_width,
            obs_height=self.policy_env_info.obs_height,
        )
        self._current_directive = directive
        self._sync_low_level_directive(directive)
        action = self._slanky_agent_policy.step(obs)
        action = self._action_with_directive_talk(
            action=action,
            directive=directive,
            step=state.step or self._step_index,
        )
        low_level_infos = dict(self._slanky_agent_policy.infos)
        goal = str(low_level_infos.get("goal", ""))
        mining = str(low_level_infos.get("mining", ""))
        target_position = str(low_level_infos.get("target", ""))
        subtask, target_kind = _slanky_goal_summary(goal, mining, target_position)
        self._infos = {
            **low_level_infos,
            "subtask": subtask,
            "summary": subtask,
            "phase": directive.objective or "",
            "target_kind": target_kind,
            "target_position": target_position,
            "heart": int(state.self_state.inventory.get("heart", 0)),
            "directive_resource_bias": directive.resource_bias or "",
            "directive_objective": directive.objective or "",
            "mining": mining,
        }
        self._previous_state = state
        self._last_global_pos = _h.absolute_position(state)
        self._last_inventory_signature = _h.inventory_signature(state)
        return action

    def _sync_low_level_directive(self, directive: MacroDirective) -> None:
        self._slanky_agent_policy.apply_strategy(
            role=directive.role,
            resource_bias=directive.resource_bias,
            step_index=self._step_index,
        )

    def _schedule_runtime_review(
        self,
        *,
        message: str,
        trigger_name: str,
        request_summary: str,
        data: dict[str, str | int | float | bool],
        extra_lines: list[str],
    ) -> None:
        self._pilot_session.schedule_runtime_log(
            record=LogRecord(
                level="warning",
                message=message,
                step=self._step_index,
                review=ReviewRequest(
                    trigger_name=trigger_name,
                    prompt=request_summary,
                ),
                data=data,
            ),
            extra_context="\n".join(
                [
                    "Recent low-level telemetry:",
                    self._runtime_positions_line(),
                    *extra_lines,
                ]
            ),
        )

    def _runtime_positions_line(self) -> str:
        return "- positions: " + " -> ".join(
            _format_runtime_position(item.position)
            for item in self._recent_runtime_observations
        )

    def _runtime_subtasks_line(self) -> str:
        return "- subtasks: " + " | ".join(
            item.subtask for item in self._recent_runtime_observations
        )

    def _runtime_targets_line(self) -> str:
        return "- targets: " + " | ".join(
            item.target_position or "-" for item in self._recent_runtime_observations
        )

    def _runtime_hearts_line(self) -> str:
        return "- hearts: " + " | ".join(
            str(item.heart) for item in self._recent_runtime_observations
        )

    def _review_ready(self, key: str, *, cooldown_steps: int) -> bool:
        last_review_step = self._runtime_review_steps.get(key)
        return (
            last_review_step is None
            or self._step_index - last_review_step >= cooldown_steps
        )

    def _mark_review_step(self, key: str) -> None:
        self._runtime_review_steps[key] = self._step_index

    def _using_seeded_starter_policy(self) -> bool:
        return (
            self._pilot_session.using_local_starter_policy
            and self._pilot_session.generation_count <= 1
            and self._pilot_session.last_generation_reason == "initial_generation"
        )

    def _maybe_schedule_starter_review(self) -> None:
        if (
            self._starter_review_step <= 0
            or self._step_index < self._starter_review_step
        ):
            return
        if not self._review_ready(
            "starter_review_checkpoint",
            cooldown_steps=_STARTER_REVIEW_RETRY_COOLDOWN_STEPS,
        ):
            return
        latest = self._recent_runtime_observations[-1]
        request_summary = (
            "Starter slanky reached the planned review checkpoint. "
            "Rewrite the local policy to keep the working base behavior, but change role, resource_bias, "
            "objective, or helper usage where the recent low-level telemetry shows it getting stuck or missing "
            "strategic opportunities."
        )
        self._schedule_runtime_review(
            message="Starter slanky review checkpoint reached.",
            trigger_name="starter_review_checkpoint",
            request_summary=request_summary,
            data={
                "subtask": latest.subtask,
                "target_kind": latest.target_kind,
                "target_position": latest.target_position,
                "objective": latest.objective or "resource_coverage",
                "directive_resource_bias": latest.directive_resource_bias or "-",
                "heart": latest.heart,
                "starter_review_step": self._starter_review_step,
            },
            extra_lines=[
                self._runtime_subtasks_line(),
                self._runtime_targets_line(),
                self._runtime_hearts_line(),
                f"- current_subtask: {latest.subtask}",
                f"- current_target_kind: {latest.target_kind}",
                f"- current_target_position: {latest.target_position}",
                f"- objective: {latest.objective or 'resource_coverage'}",
                f"- directive_resource_bias: {latest.directive_resource_bias or '-'}",
                f"- heart: {latest.heart}",
                f"- starter_review_step: {self._starter_review_step}",
            ],
        )
        self._mark_review_step("starter_review_checkpoint")

    def _refresh_runtime_observation_window(self) -> None:
        generation_count = self._pilot_session.generation_count
        seeded_starter_policy = self._using_seeded_starter_policy()
        if (
            generation_count != self._runtime_observation_generation_count
            or seeded_starter_policy != self._runtime_observation_seeded_starter_policy
        ):
            self._recent_runtime_observations.clear()
        self._runtime_observation_generation_count = generation_count
        self._runtime_observation_seeded_starter_policy = seeded_starter_policy

    def _maybe_schedule_runtime_review(self) -> None:
        current_position = self._last_global_pos
        if current_position is None:
            return
        self._refresh_runtime_observation_window()
        observation = _RuntimeObservation(
            step=self._step_index,
            position=current_position,
            subtask=str(self._infos["subtask"]),
            target_position=str(self._infos["target_position"]),
            target_kind=str(self._infos["target_kind"]),
            objective=str(self._infos["directive_objective"]),
            directive_resource_bias=str(self._infos.get("directive_resource_bias", "")),
            heart=int(self._infos.get("heart", 0)),
        )
        self._recent_runtime_observations.append(observation)
        if self._using_seeded_starter_policy():
            self._maybe_schedule_starter_review()
            return
        if self._is_two_cell_extractor_oscillation():
            if not self._review_ready(
                "runtime_oscillation", cooldown_steps=_OSCILLATION_REVIEW_COOLDOWN_STEPS
            ):
                return
            self._mark_review_step("runtime_oscillation")
            latest = self._recent_runtime_observations[-1]
            request_summary = (
                "Detected a two-cell loop while following the same extractor target. "
                "Rewrite the local policy to change role, resource_bias, or phase so the slanky low-level base "
                "can break the loop."
            )
            self._schedule_runtime_review(
                message="Two-cell extractor oscillation detected.",
                trigger_name="runtime_oscillation",
                request_summary=request_summary,
                data={
                    "subtask": latest.subtask,
                    "target_kind": latest.target_kind,
                    "target_position": latest.target_position,
                    "objective": latest.objective or "resource_coverage",
                    "oscillation_steps": self._infos.get("oscillation_steps", 0),
                },
                extra_lines=[
                    f"- subtask: {latest.subtask}",
                    f"- target_kind: {latest.target_kind}",
                    f"- target_position: {latest.target_position}",
                    f"- objective: {latest.objective or 'resource_coverage'}",
                    f"- oscillation_steps: {self._infos.get('oscillation_steps', 0)}",
                ],
            )
            return
        productive_resource = self._productive_bias_mismatch_resource()
        if productive_resource is not None:
            if not self._review_ready(
                "runtime_bias_mismatch",
                cooldown_steps=_BIAS_MISMATCH_REVIEW_COOLDOWN_STEPS,
            ):
                return
            self._mark_review_step("runtime_bias_mismatch")
            latest = self._recent_runtime_observations[-1]
            request_summary = (
                "Detected productive mining on one extractor type while the policy keeps requesting a different "
                "resource bias. Rewrite the local policy to favor the productive extractor, clear the impossible "
                "bias, or change phase."
            )
            self._schedule_runtime_review(
                message="Runtime resource bias mismatch detected.",
                trigger_name="runtime_bias_mismatch",
                request_summary=request_summary,
                data={
                    "directive_resource_bias": latest.directive_resource_bias or "-",
                    "productive_target_resource": productive_resource,
                    "target_kind": latest.target_kind,
                    "target_position": latest.target_position,
                    "objective": latest.objective or "resource_coverage",
                },
                extra_lines=[
                    self._runtime_subtasks_line(),
                    self._runtime_targets_line(),
                    f"- directive_resource_bias: {latest.directive_resource_bias or '-'}",
                    f"- productive_target_resource: {productive_resource}",
                    f"- current_target_kind: {latest.target_kind}",
                    f"- current_target_position: {latest.target_position}",
                    f"- objective: {latest.objective or 'resource_coverage'}",
                ],
            )
            return
        if self._within_post_rewrite_runtime_quiet_period():
            return
        if self._is_extractor_target_fixated():
            if not self._review_ready(
                "runtime_target_fixation",
                cooldown_steps=_TARGET_FIXATION_REVIEW_COOLDOWN_STEPS,
            ):
                return
            self._mark_review_step("runtime_target_fixation")
            latest = self._recent_runtime_observations[-1]
            request_summary = (
                "Detected prolonged fixation on one extractor while still in resource_coverage. "
                "Rewrite the local policy to change target, resource_bias, or phase."
            )
            self._schedule_runtime_review(
                message="Extractor target fixation detected.",
                trigger_name="runtime_target_fixation",
                request_summary=request_summary,
                data={
                    "subtask": latest.subtask,
                    "target_kind": latest.target_kind,
                    "target_position": latest.target_position,
                    "objective": latest.objective or "resource_coverage",
                    "oscillation_steps": self._infos.get("oscillation_steps", 0),
                },
                extra_lines=[
                    self._runtime_subtasks_line(),
                    f"- target_kind: {latest.target_kind}",
                    f"- target_position: {latest.target_position}",
                    f"- objective: {latest.objective or 'resource_coverage'}",
                    f"- oscillation_steps: {self._infos.get('oscillation_steps', 0)}",
                ],
            )
            return
        if self._is_economy_bootstrap_stagnant():
            if not self._can_schedule_stagnation_review(
                "runtime_stagnation_economy_bootstrap",
                self._bootstrap_stagnation_cooldown_steps(),
            ):
                return
            self._mark_stagnation_review_step("runtime_stagnation_economy_bootstrap")
            latest = self._recent_runtime_observations[-1]
            request_summary = (
                "Still stuck in economy_bootstrap without producing hearts. "
                "Rewrite the local policy to change target, helper usage, or phase so the cog can make strategic "
                "progress instead of mining the same lane forever."
            )
            self._schedule_runtime_review(
                message="Economy bootstrap stagnation detected.",
                trigger_name="runtime_stagnation",
                request_summary=request_summary,
                data={
                    "subtask": latest.subtask,
                    "target_kind": latest.target_kind,
                    "target_position": latest.target_position,
                    "objective": latest.objective or "economy_bootstrap",
                    "heart": latest.heart,
                    "generation_count": self._pilot_session.generation_count,
                },
                extra_lines=[
                    self._runtime_subtasks_line(),
                    self._runtime_targets_line(),
                    self._runtime_hearts_line(),
                    f"- current_subtask: {latest.subtask}",
                    f"- current_target_kind: {latest.target_kind}",
                    f"- current_target_position: {latest.target_position}",
                    f"- objective: {latest.objective or 'economy_bootstrap'}",
                    f"- heart: {latest.heart}",
                    f"- generation_count: {self._pilot_session.generation_count}",
                ],
            )
            return
        if self._is_aligner_pressure_stagnant():
            if not self._can_schedule_stagnation_review(
                "runtime_stagnation_aligner_pressure",
                _PRESSURE_STAGNATION_REVIEW_COOLDOWN_STEPS,
            ):
                return
            self._mark_stagnation_review_step("runtime_stagnation_aligner_pressure")
            latest = self._recent_runtime_observations[-1]
            request_summary = (
                "Still stuck in aligner_pressure without visible map-control progress. "
                "Rewrite the local policy to change role, resource_bias, or phase "
                "so the cog stops hovering in one lane."
            )
            self._schedule_runtime_review(
                message="Aligner pressure stagnation detected.",
                trigger_name="runtime_stagnation",
                request_summary=request_summary,
                data={
                    "subtask": latest.subtask,
                    "target_kind": latest.target_kind,
                    "target_position": latest.target_position,
                    "objective": latest.objective or "aligner_pressure",
                    "heart": latest.heart,
                    "generation_count": self._pilot_session.generation_count,
                },
                extra_lines=[
                    self._runtime_subtasks_line(),
                    self._runtime_targets_line(),
                    self._runtime_hearts_line(),
                    f"- current_subtask: {latest.subtask}",
                    f"- current_target_kind: {latest.target_kind}",
                    f"- current_target_position: {latest.target_position}",
                    f"- objective: {latest.objective or 'aligner_pressure'}",
                    f"- heart: {latest.heart}",
                    f"- generation_count: {self._pilot_session.generation_count}",
                ],
            )
            return
        if not self._is_resource_coverage_stagnant():
            return
        if not self._can_schedule_stagnation_review(
            "runtime_stagnation_resource_coverage",
            _STAGNATION_REVIEW_COOLDOWN_STEPS,
        ):
            return
        self._mark_stagnation_review_step("runtime_stagnation_resource_coverage")
        latest = self._recent_runtime_observations[-1]
        request_summary = (
            "Still stuck in resource_coverage without a strategic change. "
            "Rewrite the local policy to add or tighten an explicit escape hatch, or change target, "
            "resource_bias, or phase."
        )
        self._schedule_runtime_review(
            message="Resource coverage stagnation detected.",
            trigger_name="runtime_stagnation",
            request_summary=request_summary,
            data={
                "subtask": latest.subtask,
                "target_kind": latest.target_kind,
                "target_position": latest.target_position,
                "objective": latest.objective or "resource_coverage",
                "generation_count": self._pilot_session.generation_count,
            },
            extra_lines=[
                self._runtime_subtasks_line(),
                self._runtime_targets_line(),
                f"- current_subtask: {latest.subtask}",
                f"- current_target_kind: {latest.target_kind}",
                f"- current_target_position: {latest.target_position}",
                f"- objective: {latest.objective or 'resource_coverage'}",
                f"- generation_count: {self._pilot_session.generation_count}",
            ],
        )

    def _within_post_rewrite_runtime_quiet_period(self) -> bool:
        last_generation_step = self._pilot_session.last_generation_step
        if last_generation_step is None or self._pilot_session.generation_count <= 2:
            return False
        quiet_steps = _POST_REWRITE_RUNTIME_REVIEW_QUIET_STEPS
        if self._pilot_session.generation_count >= 5:
            quiet_steps = _HIGH_CHURN_POST_REWRITE_RUNTIME_REVIEW_QUIET_STEPS
        return self._step_index - last_generation_step < quiet_steps

    def _bootstrap_stagnation_cooldown_steps(self) -> int:
        cooldown_steps = _BOOTSTRAP_STAGNATION_REVIEW_COOLDOWN_STEPS
        if self._pilot_session.generation_count >= 6:
            return cooldown_steps * 2
        return cooldown_steps

    def _stagnation_cooldown_steps(self, base_steps: int) -> int:
        if (
            self._pilot_session.generation_count
            >= _HIGH_CHURN_GLOBAL_STAGNATION_MIN_GENERATION_COUNT
        ):
            return max(base_steps * 2, 512)
        return base_steps

    def _can_schedule_stagnation_review(self, key: str, base_steps: int) -> bool:
        cooldown_steps = self._stagnation_cooldown_steps(base_steps)
        if not self._review_ready(key, cooldown_steps=cooldown_steps):
            return False
        return (
            self._pilot_session.generation_count
            < _HIGH_CHURN_GLOBAL_STAGNATION_MIN_GENERATION_COUNT
            or self._review_ready(
                "runtime_stagnation_any", cooldown_steps=cooldown_steps
            )
        )

    def _mark_stagnation_review_step(self, key: str) -> None:
        self._mark_review_step(key)
        if (
            self._pilot_session.generation_count
            >= _HIGH_CHURN_GLOBAL_STAGNATION_MIN_GENERATION_COUNT
        ):
            self._mark_review_step("runtime_stagnation_any")

    def _is_two_cell_extractor_oscillation(self) -> bool:
        if len(self._recent_runtime_observations) < _OSCILLATION_HISTORY_STEPS:
            return False
        observations = list(self._recent_runtime_observations)[
            -_OSCILLATION_HISTORY_STEPS:
        ]
        first = observations[0]
        second = observations[1]
        if first.position == second.position:
            return False
        if not first.subtask.startswith("mine_"):
            return False
        if not first.target_kind.endswith("_extractor"):
            return False
        if not first.target_position:
            return False
        for index, observation in enumerate(observations):
            expected_position = first.position if index % 2 == 0 else second.position
            if observation.position != expected_position:
                return False
            if observation.subtask != first.subtask:
                return False
            if observation.target_kind != first.target_kind:
                return False
            if observation.target_position != first.target_position:
                return False
        return True

    def _is_resource_coverage_stagnant(self) -> bool:
        if self._step_index < _STAGNATION_REVIEW_MIN_STEP:
            return False
        if len(self._recent_runtime_observations) < _STAGNATION_HISTORY_STEPS:
            return False
        observations = list(self._recent_runtime_observations)[
            -_STAGNATION_HISTORY_STEPS:
        ]
        if any(
            observation.objective != "resource_coverage" for observation in observations
        ):
            return False
        if len({observation.subtask for observation in observations}) > 3:
            return False
        target_positions = {
            observation.target_position
            for observation in observations
            if observation.target_position
        }
        return len(target_positions) <= 2

    def _productive_bias_mismatch_resource(self) -> str | None:
        if self._step_index < _BIAS_MISMATCH_REVIEW_MIN_STEP:
            return None
        if len(self._recent_runtime_observations) < _BIAS_MISMATCH_HISTORY_STEPS:
            return None
        observations = list(self._recent_runtime_observations)[
            -_BIAS_MISMATCH_HISTORY_STEPS:
        ]
        latest = observations[-1]
        bias = latest.directive_resource_bias
        if bias not in _ELEMENTS:
            return None
        if any(
            observation.objective != "resource_coverage" for observation in observations
        ):
            return None
        if any(
            observation.directive_resource_bias != bias for observation in observations
        ):
            return None
        productive_resources = [
            observation.target_kind.removesuffix("_extractor")
            for observation in observations
            if observation.subtask.startswith("mine_")
            and observation.target_kind.endswith("_extractor")
        ]
        if len(productive_resources) < 4:
            return None
        dominant_resource = max(
            set(productive_resources), key=productive_resources.count
        )
        if dominant_resource == bias:
            return None
        if (
            productive_resources.count(dominant_resource)
            < len(productive_resources) - 1
        ):
            return None
        return dominant_resource

    def _is_economy_bootstrap_stagnant(self) -> bool:
        if self._step_index < _BOOTSTRAP_STAGNATION_REVIEW_MIN_STEP:
            return False
        if len(self._recent_runtime_observations) < _BOOTSTRAP_STAGNATION_HISTORY_STEPS:
            return False
        observations = list(self._recent_runtime_observations)[
            -_BOOTSTRAP_STAGNATION_HISTORY_STEPS:
        ]
        if any(
            observation.objective != "economy_bootstrap" for observation in observations
        ):
            return False
        if any(observation.heart > 0 for observation in observations):
            return False
        if len({observation.subtask for observation in observations}) > 4:
            return False
        target_positions = {
            observation.target_position
            for observation in observations
            if observation.target_position
        }
        return len(target_positions) <= 2

    def _is_aligner_pressure_stagnant(self) -> bool:
        if self._step_index < _PRESSURE_STAGNATION_REVIEW_MIN_STEP:
            return False
        if len(self._recent_runtime_observations) < _PRESSURE_STAGNATION_HISTORY_STEPS:
            return False
        observations = list(self._recent_runtime_observations)[
            -_PRESSURE_STAGNATION_HISTORY_STEPS:
        ]
        if any(
            observation.objective != "aligner_pressure" for observation in observations
        ):
            return False
        if len({observation.subtask for observation in observations}) > 4:
            return False
        target_positions = {
            observation.target_position
            for observation in observations
            if observation.target_position
        }
        return len(target_positions) <= 2

    def _is_extractor_target_fixated(self) -> bool:
        if self._step_index < _TARGET_FIXATION_REVIEW_MIN_STEP:
            return False
        if len(self._recent_runtime_observations) < _TARGET_FIXATION_HISTORY_STEPS:
            return False
        observations = list(self._recent_runtime_observations)[
            -_TARGET_FIXATION_HISTORY_STEPS:
        ]
        latest = observations[-1]
        if not latest.subtask.startswith("mine_"):
            return False
        if not latest.target_kind.endswith("_extractor"):
            return False
        if not latest.target_position:
            return False
        if any(
            observation.objective != "resource_coverage" for observation in observations
        ):
            return False
        if any(
            not observation.subtask.startswith("mine_") for observation in observations
        ):
            return False
        if len({observation.target_kind for observation in observations}) != 1:
            return False
        if len({observation.target_position for observation in observations}) != 1:
            return False
        positions = {observation.position for observation in observations}
        return len(positions) <= 4


class CyborgCogPolicy(MettagridSemanticPolicy):
    _session_class: type[PilotSession]
    _agent_policy_class: type[CogletPolicy]
    minimum_action_timeout_ms = 30_000
    _background_reviews_default = False

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        device: str = "cpu",
        **kwargs: Any,
    ) -> None:
        super().__init__(policy_env_info, device=device)
        self._artifact_root = resolve_debug_artifact_root(kwargs.get("artifact_dir"))
        self._slanky_config = build_slanky_config(policy_env_info)
        self._starter_review_step = max(0, int(kwargs.get("starter_review_step", 160)))
        self._slanky_shared: dict[str, Any] = {}
        self._shared_pilot_context = SharedPilotContext(
            talk_enabled=policy_env_info.talk.enabled,
            talk_max_length=policy_env_info.talk.max_length,
            talk_cooldown_steps=policy_env_info.talk.cooldown_steps,
            friendly_team_size=policy_env_info.num_agents,
        )
        self._pilot_sessions: dict[int, PilotSession] = {}
        self._pilot_session_kwargs = {
            **self._provider_session_kwargs(kwargs),
            "model": kwargs.get("model"),
            "client": kwargs.get("client"),
            "max_tokens": int(kwargs.get("max_tokens", DEFAULT_MAX_TOKENS)),
            "temperature": float(kwargs.get("temperature", DEFAULT_TEMPERATURE)),
            "goal": str(kwargs.get("goal", DEFAULT_GOAL)),
            "initial_policy_source": slanky_starter_policy_source(),
            "record_step_traces": coerce_bool_arg(
                kwargs.get("record_step_traces"), default=True
            ),
            "background_reviews": coerce_bool_arg(
                kwargs.get("background_reviews"),
                default=self._background_reviews_default,
            ),
            "shared_context": self._shared_pilot_context,
        }

    def _provider_session_kwargs(self, kwargs: dict[str, Any]) -> dict[str, Any]:
        return {}

    def configure_action_timeout_ms(self, action_timeout_ms: int) -> None:
        super().configure_action_timeout_ms(action_timeout_ms)
        timeout_seconds = self.action_timeout_ms / 1000.0
        for session in self._pilot_sessions.values():
            session.set_timeout_seconds(timeout_seconds)

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        if agent_id not in self._agent_policies:
            if agent_id not in self._pilot_sessions:
                self._pilot_sessions[agent_id] = self._session_class(
                    **self._pilot_session_kwargs,
                    timeout_seconds=self.action_timeout_ms / 1000.0,
                    artifact_store=build_pilot_artifact_store(
                        self._artifact_root, agent_id=agent_id
                    ),
                )
            self._agent_policies[agent_id] = self._agent_policy_class(
                self.policy_env_info,
                agent_id=agent_id,
                world_model=SharedWorldModel(),
                shared_claims=self._shared_claims,
                shared_junctions=self._shared_junctions,
                pilot_session=self._pilot_sessions[agent_id],
                slanky_agent_policy=SlankyAgentPolicy(
                    self.policy_env_info,
                    agent_id=agent_id,
                    config=self._slanky_config,
                    shared=self._slanky_shared,
                ),
                starter_review_step=self._starter_review_step,
            )
        return self._agent_policies[agent_id]

    def reset(self) -> None:
        self._shared_pilot_context.reset()
        for pilot_session in self._pilot_sessions.values():
            pilot_session.reset()
        self._slanky_shared.clear()
        super().reset()


def _format_runtime_position(position: tuple[int, int]) -> str:
    return f"{position[0]},{position[1]}"
