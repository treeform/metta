from __future__ import annotations

import threading
from typing import Any, cast

import cog_cyborg.runtime.execution as execution
import pytest
from cog_cyborg.runtime import (
    BoundedPolicyError,
    PolicyUpdate,
    compile_policy,
    execute_compiled_policy,
    render_sdk_reference,
)
from cog_cyborg.test_support import ScratchpadMemoryStub, build_sdk, build_state, neutral_junction
from mettagrid_sdk.sdk import (
    ActionCatalog,
    ActionDescriptor,
    HelperCapability,
    HelperCatalog,
    KnownWorldState,
    MemoryRecord,
    MettagridSDK,
    ProgressSnapshot,
)


def _execute_policy_source(
    source: str,
    sdk: MettagridSDK,
    *,
    timeout_seconds: float = execution.DEFAULT_POLICY_TIMEOUT_SECONDS,
) -> execution.PolicyExecutionResult:
    return execute_compiled_policy(compile_policy(PolicyUpdate(source=source)), sdk, timeout_seconds=timeout_seconds)


def test_compile_policy_rejects_old_signature() -> None:
    with pytest.raises(BoundedPolicyError, match="step\\(sdk\\)"):
        compile_policy(PolicyUpdate(source='def step(obs, state):\n    return "noop"'))


def test_compile_policy_rejects_imports() -> None:
    with pytest.raises(BoundedPolicyError, match="imports are not allowed"):
        compile_policy(PolicyUpdate(source='import os\n\ndef step(sdk):\n    return os.getenv("HOME")'))


def test_execute_compiled_policy_captures_logs_and_return_value() -> None:
    sdk, log = _build_sdk()

    result = _execute_policy_source(
        (
            "def step(sdk):\n"
            '    sdk.log.write(LogRecord(level="info", message="choosing target", step=sdk.state.step))\n'
            '    return {"action": "capture_junction", "target": sdk.state.visible_entities[0].entity_id}'
        ),
        sdk,
    )

    assert result.success is True
    assert result.return_value == {"action": "capture_junction", "target": "junction@1,0"}
    assert result.logs[0].message == "choosing target"
    assert log.records[0].message == "choosing target"


def test_execute_compiled_policy_captures_review_requests_from_log_records() -> None:
    sdk, log = _build_sdk()

    result = _execute_policy_source(
        (
            "def step(sdk):\n"
            '    sdk.log.register_review_trigger(ReviewTrigger(name="enemy_seen", prompt="Change plan."))\n'
            "    sdk.log.write(\n"
            "        LogRecord(\n"
            '            level="warning",\n'
            '            message="Enemy in lane.",\n'
            "            step=sdk.state.step,\n"
            '            review=ReviewRequest(trigger_name="enemy_seen", prompt="Enemy in lane."),\n'
            "        )\n"
            "    )\n"
            '    return {"action": "hold"}'
        ),
        sdk,
    )

    assert result.success is True
    assert result.review_triggers[0].name == "enemy_seen"
    assert result.logs[0].review is not None
    assert result.logs[0].review.trigger_name == "enemy_seen"
    assert log.triggers[0].prompt == "Change plan."
    assert log.records[0].review is not None
    assert log.records[0].review.prompt == "Enemy in lane."


def test_execute_compiled_policy_rejects_request_review_shorthand() -> None:
    sdk, _log = _build_sdk()

    result = _execute_policy_source(
        (
            "def step(sdk):\n"
            '    sdk.log.register_review_trigger("enemy_seen", "Change plan.", target="policy")\n'
            '    sdk.log.request_review("enemy_seen", "Enemy in lane.", target="memory")\n'
            '    return {"action": "hold"}'
        ),
        sdk,
    )

    assert result.success is False
    assert result.review_triggers[0].name == "enemy_seen"
    assert result.error_type == "AttributeError"
    assert "'BufferedLogSink' object has no attribute 'request_review'" in (result.error_message or "")


def test_execute_compiled_policy_allows_keyword_review_trigger_shorthand() -> None:
    sdk, log = _build_sdk()

    result = _execute_policy_source(
        (
            "def step(sdk):\n"
            '    sdk.log.register_review_trigger(name="enemy_seen", prompt="Change plan.", target="policy")\n'
            '    return {"action": "hold"}'
        ),
        sdk,
    )

    assert result.success is True
    assert result.review_triggers[0].name == "enemy_seen"
    assert log.triggers[0].target == "policy"


def test_execute_compiled_policy_supports_sdk_scratchpad_helpers() -> None:
    sdk, _log = _build_sdk()
    sdk.memory.replace_scratchpad("phase: resource_coverage\nstep: 12")

    result = _execute_policy_source(
        (
            "def step(sdk):\n"
            '    previous = sdk.scratchpad.split("\\n")[0]\n'
            '    if "resource_coverage" in sdk.scratchpad:\n'
            '        sdk.replace_scratchpad("phase: aligner_pressure\\nstep: 12")\n'
            '        sdk.append_scratchpad("\\nlock: junction@1,0")\n'
            '    return {"previous": previous, "phase": sdk.memory.get("phase", "missing")}'
        ),
        sdk,
    )

    assert result.success is True
    assert result.return_value == {"previous": "phase: resource_coverage", "phase": "aligner_pressure"}
    assert sdk.memory.read_scratchpad().endswith("lock: junction@1,0")


def test_execute_compiled_policy_supports_scratchpad_memory_access() -> None:
    sdk, _log = _build_sdk()
    sdk.memory.replace_scratchpad("# World Model\nphase: resource_coverage")
    memory = cast(ScratchpadMemoryStub, sdk.memory)

    result = _execute_policy_source(
        (
            "def step(sdk):\n"
            '    previous = sdk.memory.get("phase", "unknown")\n'
            '    sdk.memory["phase"] = "aligner_pressure"\n'
            '    sdk.memory["missing"] = ["oxygen", "silicon"]\n'
            '    return {"previous_phase": previous, "phase": sdk.memory["phase"]}'
        ),
        sdk,
    )

    assert result.success is True
    assert result.return_value == {"previous_phase": "resource_coverage", "phase": "aligner_pressure"}
    assert memory.get("missing") == ["oxygen", "silicon"]
    assert "aligner_pressure" in memory.read_scratchpad()


def test_execute_compiled_policy_returns_structured_failure() -> None:
    sdk, _ = _build_sdk()

    result = _execute_policy_source("def step(sdk):\n    return 1 / 0", sdk)

    assert result.success is False
    assert result.error_type == "ZeroDivisionError"


def test_execute_compiled_policy_allows_next_builtin() -> None:
    sdk, _ = _build_sdk()

    result = _execute_policy_source(
        (
            "def step(sdk):\n"
            "    return next(\n"
            "        entity.entity_id\n"
            "        for entity in sdk.state.visible_entities\n"
            "        if entity.entity_type == 'junction'\n"
            "    )"
        ),
        sdk,
    )

    assert result.success is True
    assert result.return_value == "junction@1,0"


def test_execute_compiled_policy_allows_hasattr_builtin() -> None:
    sdk, _ = _build_sdk()

    result = _execute_policy_source(
        'def step(sdk):\n    return {"step": sdk.state.step if hasattr(sdk.state, "step") else -1}',
        sdk,
    )

    assert result.success is True
    assert result.return_value == {"step": 12}


def test_execute_compiled_policy_allows_exception_builtin() -> None:
    sdk, _ = _build_sdk()

    result = _execute_policy_source(
        (
            "def step(sdk):\n"
            "    return {'parsed': _parse_int('not-an-int')}\n\n"
            "def _parse_int(text):\n"
            "    try:\n"
            "        return int(text)\n"
            "    except Exception:\n"
            "        return -1\n"
        ),
        sdk,
    )

    assert result.success is True
    assert result.return_value == {"parsed": -1}


def test_execute_compiled_policy_times_out_infinite_loop() -> None:
    sdk, _ = _build_sdk()

    result = _execute_policy_source("def step(sdk):\n    while True:\n        pass", sdk, timeout_seconds=0.01)

    assert result.success is False
    assert result.error_type == "PolicyExecutionTimeoutError"
    assert "timeout" in (result.error_message or "")


def test_execute_compiled_policy_times_out_infinite_loop_off_main_thread() -> None:
    sdk, _ = _build_sdk()
    result_holder: dict[str, execution.PolicyExecutionResult] = {}

    def _run() -> None:
        result_holder["result"] = _execute_policy_source(
            "def step(sdk):\n    while True:\n        pass",
            sdk,
            timeout_seconds=0.01,
        )

    thread = threading.Thread(target=_run)
    thread.start()
    thread.join(timeout=1.0)

    assert not thread.is_alive()
    result = result_holder["result"]
    assert result.success is False
    assert result.error_type == "PolicyExecutionTimeoutError"
    assert "timeout" in (result.error_message or "")


def test_execute_compiled_policy_times_out_without_signal_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    sdk, _ = _build_sdk()
    monkeypatch.setattr(execution, "_supports_signal_timeout", lambda: False)

    result = _execute_policy_source("def step(sdk):\n    while True:\n        pass", sdk, timeout_seconds=0.01)

    assert result.success is False
    assert result.error_type == "PolicyExecutionTimeoutError"
    assert "timeout" in (result.error_message or "")


def test_render_sdk_reference_includes_actions_helpers_and_memory() -> None:
    sdk, _ = _build_sdk()

    rendered = render_sdk_reference(sdk)

    assert "METTAGRID SDK" in rendered
    assert "game: cogsguard" in rendered
    assert "capture_junction" in rendered
    assert "select_nearest_junction" in rendered
    assert "CONTROL PRIMITIVES" in rendered
    assert "PROGRESS" in rendered
    assert "coverage stalled: 3 resources still missing" in rendered
    assert "steps_since_resource_progress: 18" in rendered
    assert "COGSGUARD NOTES" in rendered
    assert "aligner-heart-capture" in rendered
    assert "TACTICAL_LEARNINGS" in rendered
    assert "target_entity_id: exact focus lock" in rendered
    assert "resource_bias: resource-type preference only" in rendered
    assert "SCRATCHPAD" in rendered
    assert "Capture neutral junctions with hearts." in rendered
    assert "Saw neutral junction." in rendered


def _build_sdk() -> tuple[MettagridSDK, object]:
    return build_sdk(
        state=build_state(
            step=12,
            role="aligner",
            inventory={"energy": 90, "heart": 1},
            labels=["friendly"],
            status=["has_heart"],
            visible_entities=[neutral_junction()],
            known_world=KnownWorldState(explored_regions=["spawn"], frontier_regions=["east_lane"]),
        ),
        actions=ActionCatalog(
            [
                ActionDescriptor(
                    name="capture_junction",
                    description="Capture a neutral junction when carrying a heart.",
                    preconditions=["adjacent_to_junction", "inventory.heart>0"],
                    terminal_reasons=["success", "missing_heart"],
                )
            ]
        ),
        helpers=cast(
            Any,
            HelperCatalog(
                [
                    HelperCapability(
                        name="select_nearest_junction",
                        description="Return the nearest visible neutral junction.",
                    )
                ]
            ),
        ),
        memory=ScratchpadMemoryStub(
            records=[
                MemoryRecord(
                    record_id="evt-1",
                    kind="event",
                    summary="Saw neutral junction.",
                    game="cogsguard",
                    step=10,
                    role_context="aligner",
                    tags=["junction", "neutral", "aligner"],
                    importance=0.8,
                )
            ],
            scratchpad="Capture neutral junctions with hearts.",
            prompt_context="=== RETRIEVED SEMANTIC MEMORY ===\n  - [event] step=10 Saw neutral junction.",
            retrieved_score=0.92,
            relevance_score=0.85,
            recency_score=0.9,
            importance_score=0.8,
        ),
        progress=ProgressSnapshot(
            objective="resource_coverage",
            summary="coverage stalled: 3 resources still missing; no resource gain for 18 steps.",
            milestones=["objective appears stalled"],
            metrics={
                "resource_types_seen": 1,
                "resource_types_missing": 3,
                "steps_since_resource_progress": 18,
                "progress_stalled": True,
            },
        ),
    )
