from __future__ import annotations

import threading
from pathlib import Path

import pytest
from cog_cyborg.providers import CodeReviewResponse
from cog_cyborg.runtime import (
    BoundedPolicyError,
    LivePolicyBundleSession,
    PolicyGenerationRecord,
)
from cog_cyborg.runtime.starter_policy import slanky_starter_policy_source
from cog_cyborg.test_support import build_artifact_store, build_sdk, build_state
from cog_cyborg.test_support import review_log as _review_log


class _FakeCodeBackend:
    def __init__(self, responses: list[CodeReviewResponse | Exception]) -> None:
        self._responses = list(responses)
        self.calls = []

    def __call__(self, request) -> CodeReviewResponse:
        self.calls.append(request)
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class _BlockingCodeBackend:
    def __init__(self, response: CodeReviewResponse) -> None:
        self._response = response
        self.calls = []
        self.entered = threading.Event()
        self.release = threading.Event()

    def __call__(self, request) -> CodeReviewResponse:
        self.calls.append(request)
        self.entered.set()
        assert self.release.wait(timeout=1.0)
        return self._response


def _build_sdk(*, step: int = 5):
    return build_sdk(
        state=build_state(
            step=step,
            shared_inventory={"carbon": 4},
            shared_objectives=["missing_resource:oxygen"],
        )
    )[0]


def test_artifact_store_writes_and_reads_generation_records(tmp_path: Path) -> None:
    store = build_artifact_store(tmp_path)

    store.append_generation_record(
        PolicyGenerationRecord(
            step=3,
            agent_id=0,
            prompt="write a policy",
            raw_response='{"set_policy":"def step(sdk):\\n    return {}"}',
            policy_source="def step(sdk):\n    return {}",
            success=True,
            metadata={"model": "fake"},
        )
    )

    records = store.read_recent_generation_records(max_entries=2)
    context = store.build_prompt_context()

    assert records[0].step == 3
    assert records[0].metadata == {"model": "fake"}
    assert "SDK GENERATION RECORDS" in context
    assert "success=True" in context


def test_live_policy_bundle_session_writes_initial_policy_once(tmp_path: Path) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy='def step(sdk):\n    return {"role": "miner"}',
            ),
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=5,
        agent_id=0,
        goal="coverage",
    )

    assert result.success is True
    assert result.return_value == {"role": "miner"}
    assert len(store.read_recent_generation_records(max_entries=10)) == 1
    assert store.read_main_source().endswith('return {"role": "miner"}')
    assert "initial_generation" in store.read_log_tail(max_chars=4000)


def test_live_policy_bundle_session_can_seed_local_starter_policy_without_backend_generation(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend([])
    session = LivePolicyBundleSession(
        backend=backend,
        initial_policy_source=slanky_starter_policy_source(),
        artifact_store=store,
    )

    result = session.execute(
        sdk=_build_sdk(step=1),
        prompt="write live policy",
        step=1,
        agent_id=0,
        goal="coverage",
    )

    assert result.success is True
    assert result.return_value == {
        "objective": "resource_coverage",
        "note": "starter_slanky",
    }
    assert store.read_main_source().endswith(
        'return {"objective": "resource_coverage", "note": "starter_slanky"}'
    )
    assert (
        store.read_recent_generation_records(max_entries=1)[0].metadata[
            "starter_policy"
        ]
        is True
    )
    assert (
        store.read_recent_generation_records(max_entries=1)[0].metadata[
            "starter_policy_name"
        ]
        == "slanky"
    )
    assert "starter_policy" in store.read_log_tail(max_chars=4000)
    assert backend.calls == []


def test_live_policy_bundle_session_keeps_monologue_tail_without_artifact_store() -> (
    None
):
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy=(
                    "def step(sdk):\n"
                    "    sdk.log.write(\n"
                    "        LogRecord(\n"
                    '            level="info",\n'
                    '            message="Enemy on east lane.",\n'
                    "            step=sdk.state.step,\n"
                    '            review=ReviewRequest(trigger_name="enemy_seen", prompt="Enemy on east lane."),\n'
                    '            data={"enemy_count": 2},\n'
                    "        )\n"
                    "    )\n"
                    '    return {"role": "miner"}'
                ),
                metadata={"raw_response_text": '{"reply":"initial"}'},
            ),
            CodeReviewResponse(
                action="policy",
                set_policy='def step(sdk):\n    return {"role": "aligner"}',
                review_summary="Enemy contact triggered a rewrite.",
                metadata={"raw_response_text": '{"reply":"rewrite"}'},
            ),
        ]
    )
    session = LivePolicyBundleSession(backend=backend)

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=5,
        agent_id=0,
        goal="pressure",
    )
    transcript = session.monologue_transcript_tail()

    assert result.success is True
    assert "## Step 5 Agent 0 runtime -> llm" in transcript
    assert "source: sdk.log.write(review=...)" in transcript
    assert "## Step 5 Agent 0 llm -> runtime" in transcript
    assert '"reply": "rewrite"' in transcript


def test_live_policy_bundle_session_rewrites_policy_and_scratchpad(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy=(
                    "def step(sdk):\n"
                    '    sdk.log.write(LogRecord(level="warning", message="Enemy on east lane.", step=sdk.state.step, '
                    'review=ReviewRequest(trigger_name="enemy_seen", prompt="Switch roles.")))\n'
                    '    return {"role": "miner"}'
                ),
                replace_scratchpad="Open with mining coverage.",
                replace_plan="# Plan\n- Open with miners",
            ),
            CodeReviewResponse(
                action="memory_and_policy",
                set_policy='def step(sdk):\n    return {"role": "aligner"}',
                replace_scratchpad="Transition into aligner pressure.",
                replace_plan="# Plan\n- Press with aligners",
                review_summary="Enemy contact triggered a rewrite.",
                metadata={"stop_reason": "end_turn", "output_tokens": 222},
            ),
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=5,
        agent_id=0,
        goal="pressure",
    )

    assert result.success is True
    assert result.return_value == {"role": "miner"}
    assert store.read_main_source().endswith('return {"role": "aligner"}')
    assert store.read_plan() == "# Plan\n- Press with aligners"
    assert store.read_scratchpad() == "Transition into aligner pressure."
    decision = store.read_recent_decision_records(max_entries=1)[0]
    assert decision.policy_updated is True
    assert decision.request_summary == "Switch roles."
    assert decision.plan_updated is True
    assert decision.metadata["stop_reason"] == "end_turn"
    assert (
        store.read_recent_generation_records(max_entries=1)[0].metadata["output_tokens"]
        == 222
    )
    initial_request = backend.calls[0]
    assert initial_request.current_plan == ""
    rewrite_request = backend.calls[1]
    assert rewrite_request.current_plan == "# Plan\n- Open with miners"
    assert "LIVE PLAN.MD" not in rewrite_request.experience_tail
    assert "PRIVATE SCRATCHPAD" not in rewrite_request.experience_tail
    assert "LIVE MAIN.PY" not in rewrite_request.experience_tail
    assert "CROSS-SESSION POLICY DOC" not in rewrite_request.experience_tail
    transcript = store.read_log_tail(max_chars=4000)
    assert "review_request:" in transcript
    assert "- source: sdk.log.write(review=...)" in transcript
    assert "plan_updated=yes" in transcript
    assert "summary: Enemy contact triggered a rewrite." in transcript
    assert "llm_response:" in transcript


def test_live_policy_bundle_session_supports_external_review_rewrites(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="memory_and_policy",
                set_policy='def step(sdk):\n    return {"role": "miner"}',
                replace_plan="# Plan\n- Open with miners",
                replace_scratchpad="Open with mining coverage.",
            ),
            CodeReviewResponse(
                action="memory_and_policy",
                set_policy='def step(sdk):\n    return {"role": "aligner"}',
                replace_plan="# Plan\n- Switch to aligner pressure",
                replace_scratchpad="Switch to aligner pressure.",
                review_summary="Objective changed.",
            ),
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    initial = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=5,
        agent_id=0,
        goal="coverage",
    )
    review = session.process_log_review(
        record=_review_log(
            trigger_name="objective:aligner_pressure",
            prompt="Objective changed to pressure.",
            step=6,
            message="Objective changed to pressure.",
        ),
        prompt="Objective changed to pressure.",
        step=6,
        agent_id=0,
        goal="pressure",
    )
    updated = session.execute(
        sdk=_build_sdk(),
        prompt="reuse live policy",
        step=7,
        agent_id=0,
        goal="pressure",
    )

    assert initial.return_value == {"role": "miner"}
    assert review.action == "memory_and_policy"
    assert updated.return_value == {"role": "aligner"}
    assert store.read_plan().endswith("aligner pressure")
    assert store.read_scratchpad() == "Switch to aligner pressure."
    assert (
        store.read_recent_decision_records(max_entries=1)[0].trigger_name
        == "objective:aligner_pressure"
    )


def test_live_policy_bundle_session_can_skip_step_trace_artifacts(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    assert store.execution_file is not None
    assert store.experience_file is not None
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy='def step(sdk):\n    return {"role": "miner"}',
            )
        ]
    )
    session = LivePolicyBundleSession(
        backend=backend, artifact_store=store, record_step_traces=False
    )

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=5,
        agent_id=0,
        goal="coverage",
    )

    assert result.success is True
    assert result.return_value == {"role": "miner"}
    assert not store.execution_file.exists()
    assert not store.experience_file.exists()
    assert store.read_recent_generation_records(max_entries=1)[0].success is True


def test_live_policy_bundle_session_drops_stale_hook_flags_on_scratchpad_replace(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    store.replace_scratchpad(
        "phase: resource_coverage\nreview_hooks_ready: true\nhooks_ready: true"
    )
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="memory",
                replace_scratchpad="phase: economy_bootstrap\nrole: miner",
                review_summary="Phase transition confirmed.",
            )
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    session.process_log_review(
        record=_review_log(
            trigger_name="phase_shift",
            prompt="Transition to economy_bootstrap.",
            step=97,
            message="Transition to economy_bootstrap.",
        ),
        prompt="Transition to economy_bootstrap.",
        step=97,
        agent_id=0,
        goal="pressure",
    )

    assert store.read_scratchpad() == "phase: economy_bootstrap\nrole: miner"


def test_live_policy_bundle_session_preserves_typed_runtime_keys_on_scratchpad_replace(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    store.replace_scratchpad(
        "phase: resource_coverage\ndeposit_cycles: 2\nreview_hooks_ready: true"
    )
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="memory",
                replace_scratchpad="phase: economy_bootstrap\ndeposit_cycles: tracked",
                review_summary="Tightened the escape hatch.",
            )
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    session.process_log_review(
        record=_review_log(
            trigger_name="runtime_stagnation",
            prompt="Tighten the coverage escape hatch.",
            step=97,
            message="Tighten the coverage escape hatch.",
        ),
        prompt="Tighten the coverage escape hatch.",
        step=97,
        agent_id=0,
        goal="pressure",
    )

    assert store.read_scratchpad() == ("phase: economy_bootstrap\ndeposit_cycles: 2")


def test_live_policy_bundle_session_uses_typed_review_requests_inside_log_records(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy=(
                    "def step(sdk):\n"
                    "    sdk.log.write(\n"
                    "        LogRecord(\n"
                    '            level="warning",\n'
                    '            message="Still mining one extractor.",\n'
                    "            step=sdk.state.step,\n"
                    "            review=ReviewRequest(\n"
                    '                trigger_name="extractor_fixation",\n'
                    '                prompt="Rewrite the opening to change target or phase.",\n'
                    "            ),\n"
                    '            data={"subtask": "mine_germanium"},\n'
                    "        )\n"
                    "    )\n"
                    '    return {"role": "miner"}'
                ),
            ),
            CodeReviewResponse(
                action="policy",
                set_policy='def step(sdk):\n    return {"role": "aligner"}',
                review_summary="Switched out of extractor fixation.",
            ),
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=24,
        agent_id=0,
        goal="coverage",
    )

    assert result.success is True
    decision = store.read_recent_decision_records(max_entries=1)[0]
    assert decision.trigger_name == "extractor_fixation"
    assert decision.request_summary == "Rewrite the opening to change target or phase."
    assert backend.calls[1].trigger_name == "extractor_fixation"


def test_live_policy_bundle_session_uses_returned_objective_in_same_step_review_metadata(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy=(
                    "def step(sdk):\n"
                    "    sdk.log.write(\n"
                    "        LogRecord(\n"
                    '            level="info",\n'
                    '            message="Moved to pressure.",\n'
                    "            step=sdk.state.step,\n"
                    '            review=ReviewRequest(trigger_name="phase_shift", prompt="Moved to pressure."),\n'
                    "        )\n"
                    "    )\n"
                    '    return {"role": "aligner", "objective": "aligner_pressure"}'
                ),
            ),
            CodeReviewResponse(
                action="memory",
                review_summary="Phase shift acknowledged.",
            ),
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=97,
        agent_id=0,
        goal="pressure",
        metadata={"objective": "resource_coverage"},
    )

    assert result.success is True
    decision = store.read_recent_decision_records(max_entries=1)[0]
    assert decision.trigger_name == "phase_shift"
    assert decision.metadata["objective"] == "aligner_pressure"
    assert (
        store.read_recent_experience_records(max_entries=1)[0].metadata["objective"]
        == "aligner_pressure"
    )


def test_live_policy_bundle_session_can_suppress_selected_review_request(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy=(
                    "def step(sdk):\n"
                    "    sdk.log.write(\n"
                    "        LogRecord(\n"
                    '            level="info",\n'
                    '            message="Moved to pressure.",\n'
                    "            step=sdk.state.step,\n"
                    '            review=ReviewRequest(trigger_name="phase_shift", prompt="Moved to pressure."),\n'
                    "        )\n"
                    "    )\n"
                    '    return {"role": "aligner", "objective": "aligner_pressure"}'
                ),
            ),
            CodeReviewResponse(
                action="memory",
                review_summary="This review should never run.",
            ),
        ]
    )
    session = LivePolicyBundleSession(
        backend=backend,
        artifact_store=store,
        should_process_review_request=lambda request, step: request.trigger_name
        != "phase_shift"
        or step < 0,
    )

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=97,
        agent_id=0,
        goal="pressure",
        metadata={"objective": "resource_coverage"},
    )

    assert result.success is True
    assert len(backend.calls) == 1
    decisions = store.read_recent_decision_records(max_entries=5)
    assert all(decision.trigger_name != "phase_shift" for decision in decisions)
    assert (
        store.read_recent_experience_records(max_entries=1)[0].metadata["objective"]
        == "aligner_pressure"
    )


def test_live_policy_bundle_session_treats_failed_reviews_as_noops(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy=(
                    "def step(sdk):\n"
                    '    sdk.log.write(LogRecord(level="warning", message="Enemy on east lane.", step=sdk.state.step, '
                    'review=ReviewRequest(trigger_name="enemy_seen", prompt="Switch roles.")))\n'
                    '    return {"role": "miner"}'
                ),
            ),
            ValueError("Code review response did not contain a JSON object"),
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=5,
        agent_id=0,
        goal="coverage",
    )

    assert result.success is True
    assert result.return_value == {"role": "miner"}
    assert store.read_main_source().endswith('return {"role": "miner"}')
    decision = store.read_recent_decision_records(max_entries=1)[0]
    assert decision.trigger_name == "enemy_seen"
    assert decision.action == "none"
    assert (
        decision.metadata["review_error"]
        == "ValueError: Code review response did not contain a JSON object"
    )
    transcript = store.read_log_tail(max_chars=4000)
    assert (
        "review_error: ValueError: Code review response did not contain a JSON object"
        in transcript
    )
    assert (
        "summary: Review failed: ValueError: Code review response did not contain a JSON object"
        in transcript
    )


def test_live_policy_bundle_session_keeps_plan_and_scratchpad_when_initial_policy_update_fails(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="memory_and_policy",
                set_policy='import os\n\ndef step(sdk):\n    return {"role": "miner"}',
                replace_scratchpad="Attempted initial scratchpad update.",
                replace_plan="# Plan\n- Avoid imports",
                metadata={
                    "raw_response_text": '{"action":"policy","set_policy":"import os"}'
                },
            )
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    with pytest.raises(BoundedPolicyError, match="imports are not allowed"):
        session.execute(
            sdk=_build_sdk(),
            prompt="write live policy",
            step=5,
            agent_id=0,
            goal="coverage",
        )

    record = store.read_recent_generation_records(max_entries=1)[0]
    assert record.success is False
    assert record.error_message is not None
    assert "imports are not allowed" in record.error_message
    assert record.raw_response == '{"action":"policy","set_policy":"import os"}'
    assert store.read_plan() == ""
    assert store.read_scratchpad() == ""
    transcript = store.read_log_tail(max_chars=4000)
    assert (
        "policy_update_error: BoundedPolicyError: imports are not allowed in sdk policy code"
        in transcript
    )
    assert "llm_response:" in transcript


def test_live_policy_bundle_session_retries_invalid_initial_policy_source(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="memory_and_policy",
                set_policy='def step(sdk):\n if True:\n return {"role": "miner"}',
                replace_scratchpad="phase: broken",
                replace_plan="# Plan\n- broken",
                metadata={"raw_response_text": '{"set_policy":"broken"}'},
            ),
            CodeReviewResponse(
                action="memory_and_policy",
                set_policy='def step(sdk):\n    return {"role": "miner"}',
                replace_scratchpad="phase: resource_coverage",
                replace_plan="# Plan\n- recover",
                metadata={"raw_response_text": '{"set_policy":"fixed"}'},
            ),
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=5,
        agent_id=0,
        goal="coverage",
    )

    assert result.success is True
    assert result.return_value == {"role": "miner"}
    assert len(backend.calls) == 2
    assert (
        "Previous output failed validation: IndentationError:"
        in backend.calls[1].prompt
    )
    record = store.read_recent_generation_records(max_entries=1)[0]
    assert record.success is True
    assert record.metadata["validation_retry_count"] == 1
    assert "IndentationError" in record.metadata["policy_retry_validation_error"]
    assert store.read_plan() == "# Plan\n- recover"
    assert store.read_scratchpad() == "phase: resource_coverage"
    decision = store.read_recent_decision_records(max_entries=1)[0]
    assert decision.policy_updated is True
    assert decision.metadata["validation_retry_count"] == 1


def test_live_policy_bundle_session_fails_loudly_after_repeated_invalid_initial_policy_source(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="memory_and_policy",
                set_policy='def step(sdk):\n if True:\n return {"role": "miner"}',
                metadata={"raw_response_text": '{"set_policy":"broken-1"}'},
            ),
            CodeReviewResponse(
                action="memory_and_policy",
                set_policy='def step(sdk):\n if True:\n return {"role": "aligner"}',
                metadata={"raw_response_text": '{"set_policy":"broken-2"}'},
            ),
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    with pytest.raises(SyntaxError, match="Generated invalid policy twice"):
        session.execute(
            sdk=_build_sdk(),
            prompt="write live policy",
            step=5,
            agent_id=0,
            goal="coverage",
        )

    assert len(backend.calls) == 2
    record = store.read_recent_generation_records(max_entries=1)[0]
    assert record.success is False
    assert record.metadata["validation_retry_count"] == 1
    assert "IndentationError" in record.metadata["policy_retry_validation_error"]
    assert "Generated invalid policy twice." in record.error_message
    assert "First validation failed: IndentationError:" in record.error_message
    assert "Retry validation failed: IndentationError:" in record.error_message
    assert store.read_main_source() == ""
    assert store.read_scratchpad() == ""
    assert store.read_plan() == ""
    decision = store.read_recent_decision_records(max_entries=1)[0]
    assert decision.policy_updated is False
    assert "Generated invalid policy twice." in decision.metadata["policy_update_error"]
    transcript = store.read_log_tail(max_chars=4000)
    assert (
        "policy_update_error: SyntaxError: Generated invalid policy twice."
        in transcript
    )


def test_live_policy_bundle_session_rolls_back_partial_policy_artifacts_when_generation_write_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy='def step(sdk):\n    return {"role": "miner"}',
            ),
            CodeReviewResponse(
                action="memory_and_policy",
                set_policy='def step(sdk):\n    return {"role": "aligner"}',
                replace_scratchpad="Attempted aligner pressure rewrite.",
                replace_plan="# Plan\n- Switch into aligner pressure",
            ),
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    initial = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=5,
        agent_id=0,
        goal="coverage",
    )
    assert initial.return_value == {"role": "miner"}
    store.replace_plan("# Plan\n- Hold with miners")
    store.replace_scratchpad("Hold east.")

    append_calls = {"count": 0}
    original_append_generation_record = store.append_generation_record

    def fail_first_generation_append(record: PolicyGenerationRecord) -> None:
        if append_calls["count"] == 0:
            append_calls["count"] += 1
            raise RuntimeError("disk full")
        original_append_generation_record(record)

    monkeypatch.setattr(store, "append_generation_record", fail_first_generation_append)

    with pytest.raises(RuntimeError, match="disk full"):
        session.process_log_review(
            record=_review_log(
                trigger_name="enemy_seen",
                prompt="Enemy on east lane.",
                step=6,
                message="Enemy on east lane.",
            ),
            prompt="rewrite live policy",
            step=6,
            agent_id=0,
            goal="pressure",
        )

    assert store.read_main_source().endswith('return {"role": "miner"}')
    assert store.read_plan() == "# Plan\n- Hold with miners"
    assert store.read_scratchpad() == "Hold east."
    failure_record = store.read_recent_generation_records(max_entries=1)[0]
    assert failure_record.success is False
    assert failure_record.error_message == "RuntimeError: disk full"

    followup = session.execute(
        sdk=_build_sdk(step=7), prompt="continue", step=7, agent_id=0, goal="coverage"
    )
    assert followup.return_value == {"role": "miner"}


def test_live_policy_bundle_session_logs_log_triggered_review_transcript(
    tmp_path: Path,
) -> None:
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy=(
                    "def step(sdk):\n"
                    "    sdk.log.write(\n"
                    "        LogRecord(\n"
                    '            level="info",\n'
                    '            message="Enemy on east lane.",\n'
                    "            step=sdk.state.step,\n"
                    '            review=ReviewRequest(trigger_name="enemy_seen", prompt="Enemy on east lane."),\n'
                    '            data={"enemy_count": 2},\n'
                    "        )\n"
                    "    )\n"
                    '    return {"role": "miner"}'
                ),
                metadata={"raw_response_text": '{"reply":"initial"}'},
            ),
            CodeReviewResponse(
                action="policy",
                set_policy='def step(sdk):\n    return {"role": "aligner"}',
                review_summary="Enemy contact triggered a rewrite.",
                metadata={
                    "raw_response_text": '{"reply":"rewrite"}',
                    "stop_reason": "end_turn",
                    "output_tokens": 222,
                    "api_latency_ms": 321.5,
                },
            ),
        ]
    )
    store = build_artifact_store(tmp_path)
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    result = session.execute(
        sdk=_build_sdk(),
        prompt="write live policy",
        step=5,
        agent_id=0,
        goal="pressure",
    )
    transcript = store.read_log_tail(max_chars=4000)
    decision = store.read_recent_decision_records(max_entries=1)[0]

    assert result.success is True
    assert decision.request_summary == "Enemy on east lane."
    assert decision.summary == "Enemy contact triggered a rewrite."
    assert decision.metadata["output_tokens"] == 222
    assert "## Step 5 Agent 0 runtime -> llm" in transcript
    assert "source: sdk.log.write(review=...)" in transcript
    assert "triggering_log: [info] Enemy on east lane." in transcript
    assert "## Step 5 Agent 0 llm -> runtime" in transcript
    assert '"reply": "rewrite"' in transcript


def test_live_policy_bundle_session_transcript_contains_only_review_traffic(
    tmp_path: Path,
) -> None:
    store = build_artifact_store(tmp_path)
    backend = _FakeCodeBackend(
        [
            CodeReviewResponse(
                action="policy",
                set_policy=(
                    "def step(sdk):\n"
                    '    return {"role": "miner", "objective": "resource_coverage", "note": f"step={sdk.state.step}"}'
                ),
            )
        ]
    )
    session = LivePolicyBundleSession(backend=backend, artifact_store=store)

    first = session.execute(
        sdk=_build_sdk(step=1),
        prompt="write live policy",
        step=1,
        agent_id=0,
        goal="coverage",
    )
    second = session.execute(
        sdk=_build_sdk(step=2),
        prompt="reuse live policy",
        step=2,
        agent_id=0,
        goal="coverage",
    )
    transcript = store.read_log_tail(max_chars=4000)

    assert first.success is True
    assert second.success is True
    assert "## Step 1 Agent 0 runtime -> llm" in transcript
    assert "## Step 1 Agent 0 llm -> runtime" in transcript
    assert "## Step 2 Agent 0 runtime -> llm" not in transcript
    assert (
        "return: {'role': 'miner', 'objective': 'resource_coverage', 'note': 'step=1'}"
        not in transcript
    )
    assert (
        "return: {'role': 'miner', 'objective': 'resource_coverage', 'note': 'step=2'}"
        not in transcript
    )
