from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, cast

from cog_cyborg.memory import MemoryStore
from cog_cyborg.policy.anthropic_pilot import AnthropicCyborgPolicy
from cog_cyborg.policy.pilot_base import PilotAgentPolicy
from cog_cyborg.providers import CodeReviewRequest, CodeReviewResponse, coerce_code_review_response
from cog_cyborg.runtime import ArtifactStore
from cog_cyborg.runtime.pilot_runtime_common import (
    PilotSession,
    build_code_review_prompt,
    build_pilot_artifact_store,
    build_pilot_memory_store,
)
from cog_cyborg.test_support import build_artifact_store
from cog_cyborg.test_support import build_state as _support_build_state
from mettagrid_sdk.sdk import (
    GridPosition,
    LogRecord,
    ReviewRequest,
    SemanticEvent,
)

from cogames.games.cogs_vs_clips.missions.machina_1 import make_cogsguard_mission
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


class _FakeBackend:
    """Returns canned JSON responses, recording each request."""

    def __init__(self, texts: str | list[str]) -> None:
        self._texts = [texts] if isinstance(texts, str) else list(texts)
        self.calls: list[CodeReviewRequest] = []

    def __call__(self, request: CodeReviewRequest) -> CodeReviewResponse:
        self.calls.append(request)
        assert self._texts
        text = self._texts[0] if len(self._texts) == 1 else self._texts.pop(0)
        return coerce_code_review_response(text)


class _BlockingBackend:
    def __init__(self, texts: str | list[str], *, blocking_call_index: int) -> None:
        self._texts = [texts] if isinstance(texts, str) else list(texts)
        self._blocking_call_index = blocking_call_index
        self.calls: list[CodeReviewRequest] = []
        self.entered = threading.Event()
        self.release = threading.Event()

    def __call__(self, request: CodeReviewRequest) -> CodeReviewResponse:
        call_index = len(self.calls)
        self.calls.append(request)
        assert self._texts
        text = self._texts[0] if len(self._texts) == 1 else self._texts.pop(0)
        if call_index == self._blocking_call_index:
            self.entered.set()
            assert self.release.wait(timeout=1.0)
        return coerce_code_review_response(text)


class _RecordingPilotSession:
    """Minimal stub that records runtime reviews for telemetry tests."""

    def __init__(self) -> None:
        self.artifact_store = None
        self.generation_count = 1
        self.last_generation_step: int | None = None
        self.runtime_reviews: list[dict[str, str]] = []

    def monologue_transcript_tail(self) -> str:
        return ""

    def schedule_runtime_log(
        self,
        *,
        record: LogRecord,
        extra_context: str,
    ) -> None:
        assert record.review is not None
        self.runtime_reviews.append(
            {
                "trigger_name": record.review.trigger_name,
                "request_summary": record.review.prompt or record.message,
                "extra_context": extra_context,
            }
        )


def test_agent_policy_infos_keep_curated_subset() -> None:
    agent_policy, _recording_session = _make_agent_policy_with_recording()
    agent_policy._infos = {
        "role": "miner",
        "subtask": "mine_silicon",
        "summary": "mine_silicon",
        "phase": "resource_coverage",
        "heart": 2,
        "hp": 50,
        "target_kind": "silicon_extractor",
        "target_position": "12,10",
        "directive_role": "miner",
        "directive_resource_bias": "silicon",
        "directive_objective": "resource_coverage",
        "directive_note": "hold east",
        "directive_target_entity_id": "extractor-1",
        "directive_target_region": "east",
        "safe_distance": 3,
        "macro_note": "frontier=1 best_cover=0",
    }

    assert agent_policy.infos == {
        "subtask": "mine_silicon",
        "phase": "resource_coverage",
        "target_kind": "silicon_extractor",
        "target_position": "12,10",
    }


def test_agent_policy_infos_omit_empty_optional_fields() -> None:
    agent_policy, _recording_session = _make_agent_policy_with_recording()
    agent_policy._infos = {
        "role": "miner",
        "subtask": "get_miner_gear",
        "phase": "regear",
        "heart": 0,
        "hp": 40,
        "target_kind": "",
        "target_position": "",
        "directive_objective": "",
        "directive_resource_bias": "",
    }

    assert agent_policy.infos == {
        "subtask": "get_miner_gear",
        "phase": "regear",
    }


def _directive_policy_source(
    *,
    role: str = "miner",
    note: str = "opening coverage",
    review_trigger_name: str = "enemy_seen",
    review_step: int | None = None,
) -> str:
    lines = [
        "def step(sdk):",
        "    agent_id = sdk.helpers.agent_id()",
        "    objectives = sdk.helpers.shared_objectives()",
        "    current = next(",
        "        (item.split(':', 1)[1] for item in objectives if item.startswith('current_objective:')),",
        "        'resource_coverage',",
        "    )",
        "    resources = ['carbon', 'oxygen', 'germanium', 'silicon']",
    ]
    if review_step is not None:
        lines.extend(
            [
                f"    if sdk.state.step == {review_step}:",
                "        sdk.log.write(",
                "            LogRecord(",
                '                level="warning",',
                '                message="Switch roles.",',
                "                step=sdk.state.step,",
                (
                    f'                review=ReviewRequest(trigger_name="{review_trigger_name}", '
                    'prompt="Switch roles.", target="policy"),'
                ),
                "            )",
                "        )",
            ]
        )
    if role == "miner":
        lines.extend(
            [
                "    return {",
                "        'role': 'miner',",
                "        'resource_bias': resources[agent_id % len(resources)],",
                "        'objective': current,",
                f"        'note': {note!r},",
                "    }",
            ]
        )
    else:
        lines.append(f"    return {{'role': {role!r}, 'objective': current, 'note': {note!r}}}")
    return "\n".join(lines)


def _review_response(
    policy_source: str,
    *,
    scratchpad: str = "",
    plan: str = "",
    review_summary: str = "",
) -> str:
    payload = {
        "set_policy": policy_source,
        "review_summary": review_summary,
    }
    if scratchpad:
        payload["replace_scratchpad"] = scratchpad
    if plan:
        payload["replace_plan"] = plan
    return json.dumps(payload)


def _build_state(
    *,
    step: int,
    agent_id: int = 2,
    shared_inventory: dict[str, int] | None = None,
    inventory: dict[str, int] | None = None,
    recent_events: list[SemanticEvent] | None = None,
):
    return _support_build_state(
        step=step,
        agent_id=agent_id,
        shared_inventory=shared_inventory,
        inventory=inventory,
        recent_events=recent_events,
    )


def _make_session(texts: str | list[str], **kwargs) -> tuple[PilotSession, _FakeBackend]:
    backend = _FakeBackend(texts)
    session = PilotSession(backend=backend, **kwargs)
    return session, backend


def _make_blocking_session(
    texts: str | list[str], *, blocking_call_index: int, **kwargs
) -> tuple[PilotSession, _BlockingBackend]:
    backend = _BlockingBackend(texts, blocking_call_index=blocking_call_index)
    session = PilotSession(backend=backend, **kwargs)
    return session, backend


def _prompt_text(backend: _FakeBackend, call_index: int) -> str:
    """Extract the prompt that was built for a given backend call."""
    request = backend.calls[call_index]
    return build_code_review_prompt(request)


def _wait_for(predicate, *, timeout: float = 1.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    assert predicate()


def test_build_code_review_prompt_includes_goal_and_trigger() -> None:
    request = CodeReviewRequest(
        agent_id=1,
        step=10,
        goal="Cover east lane",
        trigger_name="phase_shift",
        prompt="Shift to economy_bootstrap.",
    )
    prompt = build_code_review_prompt(request)
    assert "Goal: Cover east lane" in prompt
    assert "Trigger: phase_shift" in prompt
    assert "Shift to economy_bootstrap." in prompt


def test_build_code_review_prompt_initial_generation() -> None:
    request = CodeReviewRequest(
        agent_id=1,
        step=1,
        trigger_name="initial_generation",
        prompt="Generate the initial policy.",
    )
    prompt = build_code_review_prompt(request)
    assert "initial generation" in prompt.lower()
    assert '"set_policy" is required' in prompt


def test_pilot_session_generates_typed_directives() -> None:
    session, _ = _make_session(_review_response(_directive_policy_source(note="opening coverage")))
    memory = MemoryStore()

    directive = session.directive_for_state(_build_state(step=1), memory=memory)

    assert directive.role == "miner"
    assert directive.resource_bias == "germanium"
    assert directive.objective == "resource_coverage"
    assert directive.note == "opening coverage"
    assert session.generation_count == 1

    bootstrap_directive = session.directive_for_state(
        _build_state(
            step=20,
            shared_inventory={"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1},
        ),
        memory=memory,
    )

    assert bootstrap_directive.role == "miner"
    assert bootstrap_directive.objective == "economy_bootstrap"
    assert bootstrap_directive.note == "opening coverage"
    assert session.generation_count == 1


def test_pilot_session_tracks_live_returned_objective() -> None:
    session, _ = _make_session(
        _review_response(
            'def step(sdk):\n    return {"role": "aligner", "objective": "aligner_pressure", "note": "force pressure"}'
        )
    )
    memory = MemoryStore()

    directive = session.directive_for_state(_build_state(step=1), memory=memory)

    assert directive.objective == "aligner_pressure"
    assert session.current_objective == "aligner_pressure"


def test_pilot_session_does_not_outer_replan_on_local_events_without_review_logs() -> None:
    session, backend = _make_session(_review_response(_directive_policy_source(note="opening coverage")))
    memory = MemoryStore()

    session.directive_for_state(_build_state(step=1), memory=memory)

    directive = session.directive_for_state(
        _build_state(
            step=2,
            recent_events=[
                SemanticEvent(
                    event_id="heart_acquired:2",
                    event_type="heart_acquired",
                    step=2,
                    location=GridPosition(x=0, y=0),
                    importance=0.9,
                    summary="Agent acquired a heart.",
                    evidence=["heart=1"],
                )
            ],
        ),
        memory=memory,
    )

    assert directive.role == "miner"
    assert directive.note == "opening coverage"
    assert session.generation_count == 1
    assert len(backend.calls) == 1


def test_pilot_session_does_not_outer_replan_on_objective_change_without_review_logs() -> None:
    session, backend = _make_session(_review_response(_directive_policy_source(note="opening coverage")))
    memory = MemoryStore()

    opening = session.directive_for_state(_build_state(step=1), memory=memory)
    steady = session.directive_for_state(
        _build_state(
            step=2,
            shared_inventory={"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1},
        ),
        memory=memory,
    )

    assert opening.note == "opening coverage"
    assert steady.note == "opening coverage"
    assert steady.objective == "economy_bootstrap"
    assert session.generation_count == 1
    assert len(backend.calls) == 1


def test_pilot_session_does_not_regress_objective_after_aligner_pressure() -> None:
    session, backend = _make_session(
        _review_response(
            "def step(sdk):\n"
            '    return {"role": "aligner", "objective": "aligner_pressure", "note": "pressure rewrite"}'
        )
    )
    memory = MemoryStore()

    session.directive_for_state(
        _build_state(
            step=1,
            shared_inventory={"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1, "heart": 1},
        ),
        memory=memory,
    )
    session.directive_for_state(
        _build_state(
            step=2,
            shared_inventory={"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1, "heart": 1},
        ),
        memory=memory,
    )
    steady = session.directive_for_state(
        _build_state(
            step=3,
            shared_inventory={"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1, "heart": 0},
        ),
        memory=memory,
    )

    assert steady.objective == "aligner_pressure"
    assert session.last_generation_reason == "initial_generation"
    assert len(backend.calls) == 1


def test_pilot_session_applies_runtime_review_logs() -> None:
    session, backend = _make_session(
        [
            _review_response(_directive_policy_source(note="opening coverage", review_step=2)),
            _review_response(_directive_policy_source(role="aligner", note="requested rewrite")),
        ]
    )
    memory = MemoryStore()

    first = session.directive_for_state(_build_state(step=1), memory=memory)
    second = session.directive_for_state(_build_state(step=2), memory=memory)
    third = session.directive_for_state(_build_state(step=3), memory=memory)

    assert first.role == "miner"
    assert second.role == "miner"
    assert third.role == "aligner"
    assert session.generation_count == 2
    assert session.last_generation_reason == "enemy_seen"
    assert len(backend.calls) == 2


def test_pilot_session_defers_late_phase_shift_after_high_churn() -> None:
    session, backend = _make_session(
        _review_response(
            _directive_policy_source(
                note="opening coverage",
                review_trigger_name="phase_shift",
                review_step=450,
            )
        )
    )
    memory = MemoryStore()

    opening = session.directive_for_state(_build_state(step=1), memory=memory)
    session._generation_count = 6
    session._last_generation_step = 390

    steady = session.directive_for_state(_build_state(step=450), memory=memory)

    assert opening.note == "opening coverage"
    assert steady.note == "opening coverage"
    assert session.generation_count == 6
    assert len(backend.calls) == 1


def test_pilot_session_applies_pending_runtime_reviews() -> None:
    session, backend = _make_session(
        [
            _review_response(
                _directive_policy_source(
                    note="opening coverage",
                    review_trigger_name="runtime_oscillation",
                )
            ),
            _review_response(_directive_policy_source(role="aligner", note="broke silicon loop")),
        ]
    )
    memory = MemoryStore()

    opening = session.directive_for_state(_build_state(step=1), memory=memory)
    session.schedule_runtime_log(
        record=LogRecord(
            level="warning",
            message="Two-cell extractor oscillation detected.",
            step=2,
            review=ReviewRequest(
                trigger_name="runtime_oscillation",
                prompt="Detected a two-cell mining loop around silicon.",
            ),
        ),
        extra_context=(
            "Recent low-level telemetry:\n"
            "- positions: 10,10 -> 10,11 -> 10,10 -> 10,11\n"
            "- subtask: mine_silicon\n"
            "- target_position: 12,10"
        ),
    )
    after_review = session.directive_for_state(_build_state(step=2), memory=memory)

    assert opening.role == "miner"
    assert after_review.role == "aligner"
    assert after_review.note == "broke silicon loop"
    assert session.generation_count == 2
    assert session.last_generation_reason == "runtime_oscillation"


def test_pilot_session_keeps_only_latest_queued_background_review(tmp_path: Path) -> None:
    store = build_artifact_store(tmp_path)
    session, backend = _make_blocking_session(
        [
            _review_response(
                "\n".join(
                    [
                        "def step(sdk):",
                        "    if sdk.state.step == 2:",
                        "        sdk.log.write(",
                        "            LogRecord(",
                        '                level="warning",',
                        '                message="Enemy on east lane.",',
                        "                step=sdk.state.step,",
                        ('                review=ReviewRequest(trigger_name="enemy_seen", prompt="Switch roles."),'),
                        "            )",
                        "        )",
                        "    return {",
                        "        'role': 'miner',",
                        "        'resource_bias': 'germanium',",
                        "        'objective': 'resource_coverage',",
                        "        'note': 'opening coverage',",
                        "    }",
                    ]
                )
            ),
            _review_response(_directive_policy_source(role="aligner", note="selected review")),
            _review_response(_directive_policy_source(role="miner", note="follow-up selected review")),
        ],
        blocking_call_index=1,
        background_reviews=True,
        artifact_store=store,
    )
    memory = MemoryStore()

    session.directive_for_state(_build_state(step=1), memory=memory)
    _wait_for(lambda: session.generation_count == 1)

    session.directive_for_state(_build_state(step=2), memory=memory)
    assert backend.entered.wait(timeout=1.0)

    session.schedule_runtime_log(
        record=LogRecord(
            level="warning",
            message="Two-cell extractor oscillation detected.",
            step=3,
            review=ReviewRequest(
                trigger_name="runtime_oscillation",
                prompt="Detected a two-cell mining loop around silicon.",
            ),
        ),
        extra_context="Recent low-level telemetry:\n- positions: 10,10 -> 10,11 -> 10,10 -> 10,11",
    )
    session.directive_for_state(_build_state(step=3), memory=memory)

    session.schedule_runtime_log(
        record=LogRecord(
            level="warning",
            message="Two-cell extractor oscillation detected again.",
            step=4,
            review=ReviewRequest(
                trigger_name="runtime_oscillation",
                prompt="Detected a repeated two-cell mining loop around silicon.",
            ),
        ),
        extra_context="Recent low-level telemetry:\n- positions: 10,11 -> 10,10 -> 10,11 -> 10,10",
    )
    session.directive_for_state(_build_state(step=4), memory=memory)

    transcript_while_blocked = store.read_log_tail(max_chars=4000)
    assert "Switch roles." in transcript_while_blocked
    assert "Detected a two-cell mining loop around silicon." not in transcript_while_blocked
    assert "Detected a repeated two-cell mining loop around silicon." not in transcript_while_blocked

    backend.release.set()
    _wait_for(lambda: len(backend.calls) == 3)
    _wait_for(lambda: session.generation_count == 3)

    queued_prompt = _prompt_text(backend, 2)
    transcript = store.read_log_tail(max_chars=4000)
    assert "Detected a repeated two-cell mining loop around silicon." in queued_prompt
    assert "positions: 10,11 -> 10,10 -> 10,11 -> 10,10" in queued_prompt
    assert "Detected a two-cell mining loop around silicon." not in queued_prompt
    assert "Review request: Switch roles." not in queued_prompt
    assert "Detected a repeated two-cell mining loop around silicon." in transcript
    assert "Detected a two-cell mining loop around silicon." not in transcript


def test_pilot_session_drops_duplicate_background_review_while_same_review_is_inflight(tmp_path: Path) -> None:
    store = build_artifact_store(tmp_path)
    session, backend = _make_blocking_session(
        [
            _review_response(_directive_policy_source(note="opening coverage")),
            _review_response(_directive_policy_source(role="aligner", note="broke silicon loop")),
        ],
        blocking_call_index=1,
        background_reviews=True,
        artifact_store=store,
    )
    memory = MemoryStore()

    session.directive_for_state(_build_state(step=1), memory=memory)
    _wait_for(lambda: session.generation_count == 1)

    review_record = LogRecord(
        level="warning",
        message="Two-cell extractor oscillation detected.",
        step=2,
        review=ReviewRequest(
            trigger_name="runtime_oscillation",
            prompt="Detected a two-cell mining loop around silicon.",
        ),
    )
    review_context = "Recent low-level telemetry:\n- positions: 10,10 -> 10,11 -> 10,10 -> 10,11"
    session.schedule_runtime_log(record=review_record, extra_context=review_context)
    session.directive_for_state(_build_state(step=2), memory=memory)
    assert backend.entered.wait(timeout=1.0)

    session.schedule_runtime_log(record=review_record, extra_context=review_context)
    session.directive_for_state(_build_state(step=3), memory=memory)

    transcript_while_blocked = store.read_log_tail(max_chars=4000)
    assert "## Step 2 Agent 2 runtime -> llm" in transcript_while_blocked
    assert "## Step 3 Agent 2 runtime -> llm" not in transcript_while_blocked

    backend.release.set()
    _wait_for(lambda: len(backend.calls) == 2)
    _wait_for(lambda: session.generation_count == 2)

    transcript = store.read_log_tail(max_chars=4000)
    assert "## Step 3 Agent 2 runtime -> llm" not in transcript


def test_pilot_session_supports_targeted_macro_directives() -> None:
    session, _ = _make_session(
        _review_response(
            "\n".join(
                [
                    "def step(sdk):",
                    "    return {",
                    "        'role': 'aligner',",
                    "        'target_entity_id': 'junction@6,0',",
                    "        'target_region': 'west_lane',",
                    "        'objective': 'aligner_pressure',",
                    "        'note': 'lock west lane',",
                    "    }",
                ]
            )
        )
    )

    directive = session.directive_for_state(_build_state(step=1), memory=MemoryStore())

    assert directive.role == "aligner"
    assert directive.target_entity_id == "junction@6,0"
    assert directive.target_region == "west_lane"
    assert directive.objective == "aligner_pressure"
    assert directive.note == "lock west lane"


def test_pilot_review_prompt_warns_against_rotation_after_many_rewrites() -> None:
    session, _ = _make_session(_review_response(_directive_policy_source(note="opening coverage")))
    memory = MemoryStore()
    session.directive_for_state(_build_state(step=1), memory=memory)
    session._generation_count = 5

    sdk = session._build_sdk(_build_state(step=240), memory=memory)
    prompt = session._build_review_prompt(sdk, memory=memory)

    assert "High rewrite churn warning:" in prompt
    assert "do not add another miner/aligner/scrambler rotation" in prompt
    assert "simplify instead of adding more role rotations" in prompt


def test_pilot_build_sdk_surfaces_objective_and_resource_context() -> None:
    session, _ = _make_session(_review_response(_directive_policy_source(note="opening coverage")))
    memory = MemoryStore()
    session.directive_for_state(_build_state(step=1), memory=memory)

    sdk = session._build_sdk(
        _build_state(
            step=2,
            shared_inventory={"oxygen": 1},
            inventory={"carbon": 1},
        ),
        memory=memory,
    )

    assert "current_objective:resource_coverage" in sdk.helpers.shared_objectives()
    assert "seen_resource:carbon" in sdk.helpers.shared_objectives()
    assert "missing_resource:germanium" in sdk.helpers.shared_objectives()
    assert "missing_resource:silicon" in sdk.helpers.shared_objectives()


def test_pilot_prompt_makes_log_records_the_only_review_path() -> None:
    session, backend = _make_session(_review_response(_directive_policy_source(note="opening coverage")))

    session.directive_for_state(_build_state(step=1), memory=MemoryStore())

    prompt = build_code_review_prompt(backend.calls[0])
    assert 'review=ReviewRequest(trigger_name="enemy_seen", prompt="Replan after contact.")' in prompt
    assert "only in-episode way step(sdk) can request later LLM work" in prompt
    assert "there is no separate review shortcut API" in prompt
    assert "sdk.log.request_review" not in prompt
    assert "never write import or from ... import lines" in prompt
    assert "LogRecord and ReviewRequest are already available by name" in prompt
    assert "sdk.scratchpad or sdk.read_scratchpad()" in prompt
    assert "sdk.replace_scratchpad(...)" in prompt
    assert "sdk.read_plan()" in prompt
    assert "sdk.replace_plan(...)" in prompt
    assert "sdk.append_plan(...)" in prompt
    assert "Do not treat sdk.memory itself as a raw string" in prompt
    assert "do not skip phases from totals alone" in prompt
    assert "every review request must come from sdk.log.write" in prompt
    assert "keep it current with sdk.replace_plan(...)" in prompt
    assert "emit one concise sdk.log.write(LogRecord(...)) startup line at step 1" in prompt
    assert "memory.md" in prompt
    assert "plan.md" in prompt
    assert "experience_trace.jsonl" in prompt
    assert "review_transcript.log" in prompt
    assert "deposit_cycles: 3" in prompt
    assert "target_entity_id" in prompt
    assert "target_region" in prompt
    assert "use target_entity_id as the strongest control primitive" in prompt
    assert "use resource_bias only to prefer a resource type" in prompt
    assert "prefer target_entity_id over resource_bias" in prompt
    assert "do not reimplement low-level movement or mining loops in main.py" in prompt
    assert '"replace_plan":"<full plan.md text>"' in prompt
    assert 'do not add a redundant top-level "action" key' in prompt
    assert "change target_entity_id, target_region, resource_bias, role, or phase" in prompt
    assert "resource_coverage must have an explicit time/resource escape hatch" in prompt
    assert "bias toward the productive extractor" in prompt


def test_pilot_initial_generation_prompt_requires_set_policy() -> None:
    session, backend = _make_session(_review_response(_directive_policy_source(note="opening coverage")))

    session.directive_for_state(_build_state(step=1), memory=MemoryStore())

    prompt = build_code_review_prompt(backend.calls[0])
    assert "This request is initial generation for a brand-new live workspace." in prompt
    assert 'For this initial-generation response, "set_policy" is required.' in prompt
    assert "Do not return a memory-only or plan-only response." in prompt
    assert 'If you only update memory.md or plan.md, omit "set_policy".' not in prompt


def test_pilot_prompt_includes_current_plan_without_duplication(tmp_path: Path) -> None:
    store = build_artifact_store(tmp_path)
    store.replace_plan("# Plan\n- Open with miners")
    session, backend = _make_session(
        _review_response(_directive_policy_source(note="opening coverage")),
        artifact_store=store,
    )

    session.directive_for_state(_build_state(step=1), memory=MemoryStore())

    prompt = build_code_review_prompt(backend.calls[0])
    assert "Current plan.md:" in prompt
    assert "# Plan\n- Open with miners" in prompt
    assert prompt.count("Workspace files:") == 1


def test_pilot_review_prompt_carries_forward_runtime_review_guidance() -> None:
    session, backend = _make_session(
        [
            _review_response(_directive_policy_source(note="opening coverage", review_step=2)),
            _review_response(_directive_policy_source(role="aligner", note="requested rewrite")),
        ]
    )
    memory = MemoryStore()

    session.directive_for_state(_build_state(step=1), memory=memory)
    session.directive_for_state(_build_state(step=2), memory=memory)

    review_prompt = build_code_review_prompt(backend.calls[1])
    assert "Compact helper capabilities:" in review_prompt
    assert "Available Cogsguard tactical skills:" in review_prompt
    assert "prefer keyed sdk.memory[...] updates" in review_prompt
    assert "prefer milestone logs with LogRecord(..., review=ReviewRequest(...))" in review_prompt
    assert "use target_entity_id for one exact extractor or junction" in review_prompt
    assert "do not describe resource_bias as a lock" in review_prompt
    assert "change target_entity_id, target_region, resource_bias, or phase" in review_prompt
    assert "change the opening policy itself" in review_prompt
    assert 'If you only update memory.md or plan.md, omit "set_policy".' in review_prompt


def test_pilot_session_persists_per_agent_artifacts(tmp_path: Path) -> None:
    artifact_store = build_pilot_artifact_store(tmp_path, agent_id=0)
    assert artifact_store is not None
    session, _ = _make_session(
        _review_response(
            _directive_policy_source(note="opening coverage"),
            scratchpad="phase: resource_coverage",
            plan="## Plan\n- Cover east lane",
        ),
        artifact_store=artifact_store,
    )
    memory = build_pilot_memory_store(artifact_store)
    session.directive_for_state(_build_state(step=1), memory=memory)

    assert artifact_store.main_file is not None
    assert artifact_store.main_file.exists()
    assert "def step(sdk):" in artifact_store.main_file.read_text()
    assert artifact_store.read_scratchpad() == "phase: resource_coverage"
    assert "Cover east lane" in artifact_store.read_plan()
    assert artifact_store.log_file is not None
    assert "initial_generation" in artifact_store.log_file.read_text(encoding="utf-8")


def test_pilot_session_exposes_live_plan_helpers_to_generated_policy(tmp_path: Path) -> None:
    store = build_artifact_store(tmp_path)
    session, _ = _make_session(
        _review_response(
            "\n".join(
                [
                    "def step(sdk):",
                    "    plan = sdk.read_plan()",
                    "    if not plan:",
                    "        sdk.replace_plan('# Plan\\n- Hold east lane')",
                    "        plan = sdk.read_plan()",
                    "    return {'role': 'miner', 'objective': 'resource_coverage', 'note': plan.splitlines()[-1]}",
                ]
            )
        ),
        artifact_store=store,
    )

    directive = session.directive_for_state(_build_state(step=1), memory=MemoryStore())

    assert directive.note == "- Hold east lane"
    assert store.read_plan() == "# Plan\n- Hold east lane"


def test_build_memory_store_reloads_persisted_semantic_memory_and_scratchpad(tmp_path: Path) -> None:
    artifact_store = build_pilot_artifact_store(tmp_path, agent_id=0)
    assert artifact_store is not None
    memory = build_pilot_memory_store(artifact_store)
    memory.append_event(
        record_id="evt-1",
        event_type="enemy_seen",
        summary="Enemy spotted east.",
        game="cogsguard",
        step=3,
        role_context="aligner",
    )

    reloaded = build_pilot_memory_store(artifact_store)

    assert [record.summary for record in reloaded.recent_records(limit=1)] == ["Enemy spotted east."]
    scratchpad_only_store = ArtifactStore(scratchpad_file=tmp_path / "memory-only.md")
    build_pilot_memory_store(scratchpad_only_store)["goal"] = "hold east"
    assert build_pilot_memory_store(scratchpad_only_store)["goal"] == "hold east"


def _make_agent_policy_with_recording() -> tuple[PilotAgentPolicy, _RecordingPilotSession]:
    """Build a PilotAgentPolicy wired to a _RecordingPilotSession via PilotCyborgPolicy.

    We use the Anthropic subclasses as concrete implementations since PilotCyborgPolicy
    is abstract; the telemetry logic lives entirely in the base PilotAgentPolicy.
    """
    mission = make_cogsguard_mission(num_agents=1, max_steps=max(900, 1))
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())
    recording_session = _RecordingPilotSession()

    # We need a concrete CyborgPolicy to get a real agent_policy;
    # use Anthropic as the concrete subclass.
    class _FakeTextBlock:
        def __init__(self, text: str) -> None:
            self.text = text

    class _FakeMessages:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        def create(self, **kwargs):
            self.calls.append(kwargs)
            return type("FakeResponse", (), {"content": [_FakeTextBlock("")]})()

    class _FakeClient:
        def __init__(self) -> None:
            self.messages = _FakeMessages()

    policy = AnthropicCyborgPolicy(env_info, model="fake", client=_FakeClient())
    agent_policy = cast(PilotAgentPolicy, policy.agent_policy(0))
    cast(Any, agent_policy)._pilot_session = recording_session
    return agent_policy, recording_session


def test_agent_policy_requests_review_for_two_cell_oscillation() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()

    positions = [(10, 10), (10, 11), (10, 10), (10, 11), (10, 10), (10, 11)]
    for step, position in enumerate(positions, start=1):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": "mine_silicon",
            "summary": "mine_silicon",
            "target_kind": "silicon_extractor",
            "target_position": "12,10",
            "directive_objective": "resource_coverage",
            "oscillation_steps": 6,
        }
        agent_policy._maybe_schedule_runtime_review()

    assert len(recording_session.runtime_reviews) == 1
    review = recording_session.runtime_reviews[0]
    assert review["trigger_name"] == "runtime_oscillation"
    assert "two-cell loop" in review["request_summary"]
    assert "change target, resource_bias, or phase" in review["request_summary"]
    assert "mine_silicon" in review["extra_context"]
    assert "12,10" in review["extra_context"]
    assert "oscillation_steps: 6" in review["extra_context"]


def test_agent_policy_requests_review_for_extractor_target_fixation() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()

    positions = [(10, 10), (10, 11), (10, 12), (10, 11), (10, 10)] * 2
    for step, position in enumerate(positions, start=24):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": "mine_germanium",
            "summary": "mine_germanium",
            "target_kind": "germanium_extractor",
            "target_position": "-8,10",
            "directive_objective": "resource_coverage",
            "oscillation_steps": 0,
        }
        agent_policy._maybe_schedule_runtime_review()

    assert len(recording_session.runtime_reviews) == 1
    review = recording_session.runtime_reviews[0]
    assert review["trigger_name"] == "runtime_target_fixation"
    assert "prolonged fixation on one extractor" in review["request_summary"]
    assert "change target, resource_bias, or phase" in review["request_summary"]
    assert "germanium_extractor" in review["extra_context"]
    assert "-8,10" in review["extra_context"]


def test_agent_policy_requests_review_for_productive_bias_mismatch() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()

    positions = [(10, 10), (10, 11), (10, 12), (10, 11), (10, 10), (10, 9), (10, 10), (10, 11)]
    for step, position in enumerate(positions, start=24):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": "mine_germanium",
            "summary": "mine_germanium",
            "target_kind": "germanium_extractor",
            "target_position": "-8,10",
            "directive_objective": "resource_coverage",
            "directive_resource_bias": "carbon",
            "oscillation_steps": 0,
        }
        agent_policy._maybe_schedule_runtime_review()

    assert len(recording_session.runtime_reviews) == 1
    review = recording_session.runtime_reviews[0]
    assert review["trigger_name"] == "runtime_bias_mismatch"
    assert "productive mining on one extractor type" in review["request_summary"]
    assert "favor the productive extractor" in review["request_summary"]
    assert "directive_resource_bias: carbon" in review["extra_context"]
    assert "productive_target_resource: germanium" in review["extra_context"]


def test_agent_policy_does_not_review_when_bias_matches_productive_extractor() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()

    positions = [(10, 10), (10, 11), (10, 12), (10, 11), (10, 10), (10, 9), (10, 10), (10, 11)]
    for step, position in enumerate(positions, start=24):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": "mine_germanium",
            "summary": "mine_germanium",
            "target_kind": "germanium_extractor",
            "target_position": "-8,10",
            "directive_objective": "resource_coverage",
            "directive_resource_bias": "germanium",
            "oscillation_steps": 0,
        }
        agent_policy._maybe_schedule_runtime_review()

    assert recording_session.runtime_reviews == []


def test_agent_policy_requests_review_for_resource_coverage_stagnation() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()

    positions = [(10, 10), (10, 11), (10, 12), (10, 11)] * 3
    targets = ["12,10", "13,10"] * 6
    for step, (position, target_position) in enumerate(zip(positions, targets, strict=True), start=96):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": "mine_carbon",
            "summary": "mine_carbon",
            "target_kind": "carbon_extractor",
            "target_position": target_position,
            "directive_objective": "resource_coverage",
        }
        agent_policy._maybe_schedule_runtime_review()

    assert len(recording_session.runtime_reviews) == 1
    review = recording_session.runtime_reviews[0]
    assert review["trigger_name"] == "runtime_stagnation"
    assert "resource_coverage" in review["request_summary"]
    assert "generation_count: 1" in review["extra_context"]
    assert "mine_carbon" in review["extra_context"]


def test_agent_policy_can_revisit_resource_coverage_stagnation_after_a_rewrite() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 2

    positions = [(10, 10), (10, 11), (10, 12), (10, 11)] * 3
    targets = ["12,10", "13,10"] * 6
    for step, (position, target_position) in enumerate(zip(positions, targets, strict=True), start=320):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": "mine_germanium",
            "summary": "mine_germanium",
            "target_kind": "germanium_extractor",
            "target_position": target_position,
            "directive_objective": "resource_coverage",
        }
        agent_policy._maybe_schedule_runtime_review()

    assert len(recording_session.runtime_reviews) == 1
    review = recording_session.runtime_reviews[0]
    assert review["trigger_name"] == "runtime_stagnation"
    assert "escape hatch" in review["request_summary"]
    assert "generation_count: 2" in review["extra_context"]


def test_agent_policy_requests_review_for_economy_bootstrap_stagnation() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 3

    positions = [(10, 10), (10, 11), (10, 12), (10, 11)] * 3
    targets = ["-8,10", "-8,10", "-8,10", "-8,10"] * 3
    subtasks = ["mine_germanium", "mine_germanium", "deposit_resources", "find_extractors"] * 3
    for step, (position, target_position, subtask) in enumerate(
        zip(positions, targets, subtasks, strict=True),
        start=160,
    ):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": subtask,
            "summary": subtask,
            "target_kind": "germanium_extractor",
            "target_position": target_position,
            "directive_objective": "economy_bootstrap",
            "heart": 0,
        }
        agent_policy._maybe_schedule_runtime_review()

    assert len(recording_session.runtime_reviews) == 1
    review = recording_session.runtime_reviews[0]
    assert review["trigger_name"] == "runtime_stagnation"
    assert "economy_bootstrap" in review["request_summary"]
    assert "hearts: 0 | 0 | 0" in review["extra_context"]
    assert "generation_count: 3" in review["extra_context"]


def test_agent_policy_waits_before_repeating_stagnation_after_recent_rewrite() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 3
    recording_session.last_generation_step = 97

    positions = [(10, 10), (10, 11), (10, 12), (10, 11)] * 3
    targets = ["-8,10", "-8,10", "-8,10", "-8,10"] * 3
    subtasks = ["mine_germanium", "mine_germanium", "deposit_resources", "find_extractors"] * 3
    for step, (position, target_position, subtask) in enumerate(
        zip(positions, targets, subtasks, strict=True),
        start=160,
    ):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": subtask,
            "summary": subtask,
            "target_kind": "germanium_extractor",
            "target_position": target_position,
            "directive_objective": "economy_bootstrap",
            "heart": 0,
        }
        agent_policy._maybe_schedule_runtime_review()

    assert recording_session.runtime_reviews == []


def test_agent_policy_requests_review_for_aligner_pressure_stagnation() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 5

    positions = [(5, 5), (5, 6), (5, 7), (5, 6)] * 3
    targets = ["5,-32", "5,-32", "5,-32", "5,-32"] * 3
    subtasks = ["find_neutral_junction", "align_junction", "align_junction", "retreat_to_hub"] * 3
    for step, (position, target_position, subtask) in enumerate(
        zip(positions, targets, subtasks, strict=True),
        start=220,
    ):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": subtask,
            "summary": subtask,
            "target_kind": "junction",
            "target_position": target_position,
            "directive_objective": "aligner_pressure",
            "heart": 0,
        }
        agent_policy._maybe_schedule_runtime_review()

    assert len(recording_session.runtime_reviews) == 1
    review = recording_session.runtime_reviews[0]
    assert review["trigger_name"] == "runtime_stagnation"
    assert "aligner_pressure" in review["request_summary"]
    assert "target_region, role, or phase" in review["request_summary"]
    assert "current_target_kind: junction" in review["extra_context"]
    assert "generation_count: 5" in review["extra_context"]


def test_agent_policy_extends_quiet_period_after_high_churn_rewrite() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 5
    recording_session.last_generation_step = 317

    positions = [(5, 5), (5, 6), (5, 7), (5, 6)] * 3
    targets = ["5,-32", "5,-32", "5,-32", "5,-32"] * 3
    subtasks = ["find_neutral_junction", "align_junction", "align_junction", "retreat_to_hub"] * 3
    for step, (position, target_position, subtask) in enumerate(
        zip(positions, targets, subtasks, strict=True),
        start=413,
    ):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": subtask,
            "summary": subtask,
            "target_kind": "junction",
            "target_position": target_position,
            "directive_objective": "aligner_pressure",
            "heart": 0,
        }
        agent_policy._maybe_schedule_runtime_review()

    assert recording_session.runtime_reviews == []


def test_agent_policy_slows_bootstrap_stagnation_after_many_rewrites() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 6

    def feed_bootstrap_window(*, start_step: int, target_position: str) -> None:
        positions = [(10, 10), (10, 11), (10, 12), (10, 11)] * 3
        subtasks = ["mine_germanium", "mine_germanium", "deposit_resources", "find_extractors"] * 3
        for step, (position, subtask) in enumerate(zip(positions, subtasks, strict=True), start=start_step):
            agent_policy._step_index = step
            agent_policy._last_global_pos = position
            agent_policy._infos = {
                "subtask": subtask,
                "summary": subtask,
                "target_kind": "germanium_extractor",
                "target_position": target_position,
                "directive_objective": "economy_bootstrap",
                "heart": 0,
            }
            agent_policy._maybe_schedule_runtime_review()

    feed_bootstrap_window(start_step=160, target_position="-8,10")
    feed_bootstrap_window(start_step=353, target_position="-16,-2")

    assert len(recording_session.runtime_reviews) == 1
    assert recording_session.runtime_reviews[0]["trigger_name"] == "runtime_stagnation"


def test_agent_policy_revisits_aligner_pressure_after_cooldown() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 5

    def feed_pressure_window(*, start_step: int, target_position: str) -> None:
        positions = [(5, 5), (5, 6), (5, 7), (5, 6)] * 3
        subtasks = ["find_neutral_junction", "align_junction", "align_junction", "retreat_to_hub"] * 3
        for step, (position, subtask) in enumerate(zip(positions, subtasks, strict=True), start=start_step):
            agent_policy._step_index = step
            agent_policy._last_global_pos = position
            agent_policy._infos = {
                "subtask": subtask,
                "summary": subtask,
                "target_kind": "junction",
                "target_position": target_position,
                "directive_objective": "aligner_pressure",
                "heart": 0,
            }
            agent_policy._maybe_schedule_runtime_review()

    feed_pressure_window(start_step=220, target_position="5,-32")
    feed_pressure_window(start_step=317, target_position="7,-28")

    assert len(recording_session.runtime_reviews) == 2
    assert all(review["trigger_name"] == "runtime_stagnation" for review in recording_session.runtime_reviews)
    assert "current_target_position: 7,-28" in recording_session.runtime_reviews[-1]["extra_context"]


def test_agent_policy_applies_global_stagnation_cooldown_after_high_churn() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 6

    pressure_positions = [(5, 5), (5, 6), (5, 7), (5, 6)] * 3
    pressure_subtasks = ["find_neutral_junction", "align_junction", "align_junction", "retreat_to_hub"] * 3
    for step, (position, subtask) in enumerate(zip(pressure_positions, pressure_subtasks, strict=True), start=220):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": subtask,
            "summary": subtask,
            "target_kind": "junction",
            "target_position": "5,-32",
            "directive_objective": "aligner_pressure",
            "heart": 0,
        }
        agent_policy._maybe_schedule_runtime_review()

    resource_positions = [(10, 10), (10, 11), (10, 12), (10, 11)] * 3
    resource_targets = ["12,10", "13,10"] * 6
    for step, (position, target_position) in enumerate(
        zip(resource_positions, resource_targets, strict=True),
        start=320,
    ):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": "mine_carbon",
            "summary": "mine_carbon",
            "target_kind": "carbon_extractor",
            "target_position": target_position,
            "directive_objective": "resource_coverage",
        }
        agent_policy._maybe_schedule_runtime_review()

    assert len(recording_session.runtime_reviews) == 1
    assert "aligner_pressure" in recording_session.runtime_reviews[0]["request_summary"]


def test_agent_policy_slows_stagnation_reviews_after_high_churn() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 8

    def feed_pressure_window(*, start_step: int, target_position: str) -> None:
        positions = [(5, 5), (5, 6), (5, 7), (5, 6)] * 3
        subtasks = ["find_neutral_junction", "align_junction", "align_junction", "retreat_to_hub"] * 3
        for step, (position, subtask) in enumerate(zip(positions, subtasks, strict=True), start=start_step):
            agent_policy._step_index = step
            agent_policy._last_global_pos = position
            agent_policy._infos = {
                "subtask": subtask,
                "summary": subtask,
                "target_kind": "junction",
                "target_position": target_position,
                "directive_objective": "aligner_pressure",
                "heart": 0,
            }
            agent_policy._maybe_schedule_runtime_review()

    feed_pressure_window(start_step=220, target_position="5,-32")
    feed_pressure_window(start_step=317, target_position="7,-28")

    assert len(recording_session.runtime_reviews) == 1
    assert recording_session.runtime_reviews[0]["trigger_name"] == "runtime_stagnation"


def test_agent_policy_applies_global_stagnation_cooldown_after_extreme_churn() -> None:
    agent_policy, recording_session = _make_agent_policy_with_recording()
    recording_session.generation_count = 12

    pressure_positions = [(5, 5), (5, 6), (5, 7), (5, 6)] * 3
    pressure_subtasks = ["find_neutral_junction", "align_junction", "align_junction", "retreat_to_hub"] * 3
    for step, (position, subtask) in enumerate(zip(pressure_positions, pressure_subtasks, strict=True), start=220):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": subtask,
            "summary": subtask,
            "target_kind": "junction",
            "target_position": "5,-32",
            "directive_objective": "aligner_pressure",
            "heart": 0,
        }
        agent_policy._maybe_schedule_runtime_review()

    resource_positions = [(10, 10), (10, 11), (10, 12), (10, 11)] * 3
    resource_targets = ["12,10", "13,10"] * 6
    for step, (position, target_position) in enumerate(
        zip(resource_positions, resource_targets, strict=True),
        start=320,
    ):
        agent_policy._step_index = step
        agent_policy._last_global_pos = position
        agent_policy._infos = {
            "subtask": "mine_carbon",
            "summary": "mine_carbon",
            "target_kind": "carbon_extractor",
            "target_position": target_position,
            "directive_objective": "resource_coverage",
        }
        agent_policy._maybe_schedule_runtime_review()

    assert len(recording_session.runtime_reviews) == 1
    assert "aligner_pressure" in recording_session.runtime_reviews[0]["request_summary"]
