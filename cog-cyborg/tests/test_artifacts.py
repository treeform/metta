from __future__ import annotations

import gc
import os
from pathlib import Path

from cog_cyborg.memory import MemoryStore
from cog_cyborg.runtime.artifacts import ArtifactStore, render_debug_artifact_summary
from cog_cyborg.runtime.execution import PolicyExecutionRecord, PolicyExecutionResult
from cog_cyborg.runtime.models import (
    ExperienceTraceRecord,
    PolicyGenerationRecord,
    ReviewDecisionRecord,
)
from cog_cyborg.sdk_compat import GridPosition, LogRecord, MemoryQuery


def test_artifact_store_strategy_and_prompt_context(tmp_path: Path) -> None:
    strategy_file = tmp_path / "plan.md"
    log_file = tmp_path / "fastpolicy.log"
    execution_file = tmp_path / "execution.jsonl"
    store = ArtifactStore(
        strategy_file=strategy_file,
        log_file=log_file,
        execution_file=execution_file,
    )

    store.replace_plan("# Plan\n- Prioritize junction control over extractor loops.")
    store.append_execution_record(
        PolicyExecutionRecord(
            step=8,
            agent_id=0,
            policy_source="def step(sdk):\n    return 'noop'",
            result=PolicyExecutionResult(
                success=True,
                return_value="noop",
                return_repr="noop",
                logs=[LogRecord(level="info", message="selected noop", step=8)],
            ),
        )
    )
    log_file.write_text("step=7 reward=1.0\nstep=8 reward=0.0")

    context = store.build_prompt_context(max_memory_entries=3, max_strategy_chars=2000)
    for marker in (
        "LIVE PLAN.MD",
        "Prioritize junction control",
        "REVIEW TRANSCRIPT LOG",
        "step=8 reward=0.0",
        "SDK EXECUTION RECORDS",
        "selected noop",
    ):
        assert marker in context


def test_artifact_store_plan_tail_and_append_preserve_large_existing_plan(
    tmp_path: Path,
) -> None:
    strategy_file = tmp_path / "plan.md"
    store = ArtifactStore(strategy_file=strategy_file)
    original_plan = "# Plan\n" + "\n".join(
        f"- step {index:03d} {'x' * 80}" for index in range(200)
    )

    store.replace_plan(original_plan)

    strategy_tail = store.read_strategy(max_chars=120)
    assert "step 199" in strategy_tail

    store.append_plan("\n- appended follow-up")
    assert (
        strategy_file.read_text(encoding="utf-8")
        == original_plan + "\n- appended follow-up"
    )


def test_artifact_store_reads_recent_execution_records(tmp_path: Path) -> None:
    execution_file = tmp_path / "execution.jsonl"
    store = ArtifactStore(execution_file=execution_file)

    for step in range(1, 4):
        store.append_execution_record(
            PolicyExecutionRecord(
                step=step,
                agent_id=0,
                policy_source=f"def step(sdk):\n    return {step}",
                result=PolicyExecutionResult(
                    success=True,
                    return_value=step,
                    return_repr=str(step),
                ),
            )
        )

    records = store.read_recent_execution_records(max_entries=2)

    assert [record.step for record in records] == [2, 3]
    assert records[-1].result.return_repr == "3"


def test_artifact_store_reports_generation_updates_without_repeating_live_main(
    tmp_path: Path,
) -> None:
    store = ArtifactStore(
        main_file=tmp_path / "main.py",
        generation_file=tmp_path / "generation.jsonl",
    )
    store.write_main_source('def step(sdk):\n    return {"role": "miner"}')
    for step, success, error_message in ((3, True, None), (4, False, "compile failed")):
        store.append_generation_record(
            PolicyGenerationRecord(
                step=step,
                agent_id=0,
                prompt="write a policy",
                raw_response='{"set_policy":"def step(sdk):\\n    return {\\"role\\": \\"aligner\\"}"}',
                policy_source='def step(sdk):\n    return {"role": "aligner"}',
                success=success,
                error_message=error_message,
            )
        )

    context = store.build_prompt_context()

    assert "LIVE MAIN.PY" in context
    assert 'return {"role": "miner"}' in context
    assert "SDK GENERATION RECORDS" in context
    assert "policy_updated=yes" in context
    assert "success=False" in context
    assert "policy_updated=no" in context
    assert 'return {"role": "aligner"}' not in context


def test_artifact_store_reports_failed_generation_without_live_main(
    tmp_path: Path,
) -> None:
    store = ArtifactStore(generation_file=tmp_path / "generation.jsonl")
    store.append_generation_record(
        PolicyGenerationRecord(
            step=3,
            agent_id=0,
            prompt="write a policy",
            raw_response='{"set_policy":"def step(sdk):\\n    return {\\"role\\": \\"aligner\\"}"}',
            policy_source='def step(sdk):\n    return {"role": "aligner"}',
            success=False,
            error_message="compile failed",
        )
    )

    context = store.build_prompt_context()

    assert "success=False" in context
    assert "policy_updated=no" in context
    assert "LIVE MAIN.PY" not in context


def test_artifact_store_supports_live_bundle_files(tmp_path: Path) -> None:
    main_file = tmp_path / "main.py"
    plan_file = tmp_path / "plan.md"
    scratchpad_file = tmp_path / "memory.md"
    experience_file = tmp_path / "experience.jsonl"
    decision_file = tmp_path / "decisions.jsonl"
    store = ArtifactStore(
        main_file=main_file,
        strategy_file=plan_file,
        scratchpad_file=scratchpad_file,
        experience_file=experience_file,
        decision_file=decision_file,
    )

    store.write_main_source('def step(sdk):\n    return {"role": "miner"}')
    store.replace_plan("# Plan\n- Open with miners\n- Shift on pressure")
    store.replace_scratchpad("Open with mining coverage.")
    store.append_scratchpad("\nShift to aligners on contact.")
    store.append_experience_record(
        ExperienceTraceRecord(
            step=3,
            agent_id=0,
            summary="Enemy spotted east.",
            policy_source="main.py",
            return_repr='{"role":"miner"}',
            logs=["info:opening coverage"],
        )
    )
    store.append_decision_record(
        ReviewDecisionRecord(
            step=3,
            agent_id=0,
            trigger_name="enemy_seen",
            action="memory_and_policy",
            request_summary="Enemy contact triggered a rewrite.",
            summary="Rotate toward pressure lanes.",
            policy_updated=True,
            scratchpad_updated=True,
            plan_updated=True,
        )
    )

    context = store.build_prompt_context()

    assert 'return {"role": "miner"}' in store.read_main_source()
    assert store.read_main_source().startswith("def step(sdk):")
    assert os.access(main_file, os.X_OK)
    assert "Shift on pressure" in store.read_plan()
    assert "aligners on contact" in store.read_scratchpad()
    assert (
        store.read_recent_experience_records(max_entries=1)[0].summary
        == "Enemy spotted east."
    )
    assert (
        store.read_recent_decision_records(max_entries=1)[0].trigger_name
        == "enemy_seen"
    )
    for marker in (
        "LIVE MAIN.PY",
        "LIVE PLAN.MD",
        "PRIVATE SCRATCHPAD",
        "EXPERIENCE TRACE",
        "REVIEW DECISIONS",
    ):
        assert marker in context


def test_artifact_store_exposes_code_mode_bundle_layout(tmp_path: Path) -> None:
    store = ArtifactStore.for_code_mode_bundle(
        tmp_path, log_file_name="review_transcript.log"
    )

    store.write_main_source(
        'def step(sdk):\n    return {"objective": "resource_coverage"}'
    )

    assert store.main_file == tmp_path / "main.py"
    assert store.strategy_file == tmp_path / "plan.md"
    assert store.scratchpad_file == tmp_path / "memory.md"
    assert store.experience_file == tmp_path / "experience_trace.jsonl"
    assert store.decision_file == tmp_path / "decision_log.jsonl"
    assert store.log_file == tmp_path / "review_transcript.log"
    assert store.semantic_memory_file == tmp_path / "pilot_semantic_memory.jsonl"
    assert store.main_file is not None
    assert store.main_file.read_text(encoding="utf-8").startswith(
        "#!/usr/bin/env python3\n"
    )
    assert store.read_main_source().startswith("def step(sdk):")


def test_artifact_store_ignores_missing_main_file_during_chmod(
    tmp_path: Path, monkeypatch
) -> None:
    store = ArtifactStore(main_file=tmp_path / "main.py")
    original_stat = Path.stat

    def flaky_stat(path: Path):
        if path == store.main_file:
            raise FileNotFoundError
        return original_stat(path)

    monkeypatch.setattr(Path, "stat", flaky_stat)

    store.write_main_source('def step(sdk):\n    return {"role": "miner"}')

    assert store.main_file is not None
    assert store.main_file.read_text(encoding="utf-8").startswith(
        "#!/usr/bin/env python3\n"
    )


def test_artifact_store_append_lock_cache_does_not_retain_completed_paths(
    tmp_path: Path,
) -> None:
    log_file = tmp_path / "review_transcript.log"
    ArtifactStore(log_file=log_file)

    ArtifactStore._append_text_atomic(log_file, "step=1 compiled\n")
    gc.collect()

    assert log_file.read_text(encoding="utf-8") == "step=1 compiled\n"
    assert log_file.resolve() not in ArtifactStore._append_locks


def test_artifact_store_builds_retrieved_semantic_context(tmp_path: Path) -> None:
    semantic_memory_file = tmp_path / "semantic_memory.jsonl"
    store = ArtifactStore(semantic_memory_file=semantic_memory_file)
    memory_store = MemoryStore(backing_file=semantic_memory_file)

    memory_store.append_belief(
        record_id="belief-east",
        belief_type="east_lane_contested",
        summary="East lane is contested and risky for aligners.",
        game="cogsguard",
        step=40,
        role_context="aligner",
        tags=["junction", "east_lane", "aligner"],
        importance=0.95,
        confidence=0.8,
    )
    memory_store.append_event(
        record_id="evt-hub",
        event_type="deposit_complete",
        summary="Miner deposited safely at the west hub.",
        game="cogsguard",
        step=41,
        role_context="miner",
        tags=["hub", "west_lane", "miner"],
        importance=0.4,
        location=GridPosition(x=-2, y=0),
    )

    context = store.build_prompt_context(
        memory_query=MemoryQuery(
            game="cogsguard",
            step=45,
            role_context="aligner",
            target_tags=["junction", "east_lane", "aligner"],
            text="What should aligners remember about the east junction lane?",
        )
    )

    assert "RETRIEVED SEMANTIC MEMORY" in context
    assert "East lane is contested and risky for aligners." in context
    assert "Miner deposited safely" not in context


def test_artifact_store_can_exclude_live_workspace_files_from_prompt_context(
    tmp_path: Path,
) -> None:
    store = ArtifactStore(
        main_file=tmp_path / "main.py",
        strategy_file=tmp_path / "plan.md",
        scratchpad_file=tmp_path / "memory.md",
        experience_file=tmp_path / "experience.jsonl",
    )
    store.write_main_source('def step(sdk):\n    return {"role": "miner"}')
    store.replace_plan("# Plan\n- Open with miners")
    store.replace_scratchpad("Hold east lane.")
    store.append_experience_record(
        ExperienceTraceRecord(
            step=3, agent_id=0, summary="Enemy spotted east.", policy_source="main.py"
        )
    )

    context = store.build_prompt_context(
        include_main_source=False,
        include_plan=False,
        include_scratchpad=False,
    )

    assert "LIVE MAIN.PY" not in context
    assert "LIVE PLAN.MD" not in context
    assert "PRIVATE SCRATCHPAD" not in context
    assert "EXPERIENCE TRACE" in context


def test_artifact_store_appends_log_text(tmp_path: Path) -> None:
    log_file = tmp_path / "pilot.log"
    store = ArtifactStore(log_file=log_file)

    store.append_log_text("step=1 policy compiled\n")
    store.append_log_text("step=2 review requested\n")

    assert "step=1 policy compiled" in store.read_log_tail()
    assert "step=2 review requested" in store.read_log_tail()


def test_render_debug_artifact_summary_surfaces_transcript_errors(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "agent-0" / "review_transcript.log"
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    transcript_path.write_text(
        "\n".join(
            [
                "## Step 25 Agent 0 runtime -> llm",
                "error: TypeError: 'SemanticEntity' object is not subscriptable",
                "## Step 26 Agent 0 runtime -> llm",
                "error: ValueError: boom",
            ]
        ),
        encoding="utf-8",
    )

    summary = render_debug_artifact_summary(tmp_path, tail_lines=10)

    assert "Policy Debug Artifacts" in summary
    assert "agent-0 errors" in summary
    assert "SemanticEntity" in summary
    assert "error: ValueError: boom" in summary
    assert "transcript tail" not in summary
