from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import TypeVar

from cog_cyborg.memory.store import MemoryStore
from cog_cyborg.runtime import ArtifactStore, ExperienceTraceRecord, ReviewDecisionRecord
from mettagrid_sdk.sdk import BeliefMemoryRecord, EventMemoryRecord, MemoryRecord, MettagridState
from pydantic import BaseModel

from cog_cognition.reflection.models import ArtifactExperienceSummary, TacticalBelief

_DEFAULT_MIN_IMPORTANCE = 0.6
_DEFAULT_MIN_EVENT_COUNT = 2
_RECENT_BELIEF_WINDOW = 30
_REGION_SUFFIXES = ("_lane", "_region")
_RecordT = TypeVar("_RecordT", bound=BaseModel)


class ReflectionEngine:
    def __init__(
        self,
        *,
        min_importance: float = _DEFAULT_MIN_IMPORTANCE,
        min_event_count: int = _DEFAULT_MIN_EVENT_COUNT,
        recent_limit: int = 24,
    ) -> None:
        self._min_importance = min_importance
        self._min_event_count = min_event_count
        self._recent_limit = recent_limit

    def reflect(self, state: MettagridState, memory: MemoryStore) -> list[BeliefMemoryRecord]:
        recent_records = memory.recent_records(limit=self._recent_limit)
        event_records = [record for record in recent_records if isinstance(record, EventMemoryRecord)]
        beliefs = self._synthesize_beliefs(state, event_records)

        created_records = []
        for index, belief in enumerate(beliefs, start=1):
            if _has_recent_duplicate(recent_records, belief, state):
                continue
            created_records.append(
                memory.append_belief(
                    record_id=f"belief:{belief.belief_type}:{state.step}:{index}",
                    belief_type=belief.belief_type,
                    summary=belief.summary,
                    game=state.game,
                    step=state.step,
                    role_context=belief.role_context,
                    tags=belief.tags,
                    importance=belief.importance,
                    confidence=belief.confidence,
                    source="reflection",
                    evidence_ids=belief.evidence_ids,
                    location=belief.location,
                    region_id=belief.region_id,
                )
            )
        return created_records

    def _synthesize_beliefs(
        self,
        state: MettagridState,
        event_records: list[EventMemoryRecord],
    ) -> list[TacticalBelief]:
        beliefs = []
        beliefs.extend(_lane_contested_beliefs(state, event_records, self._min_importance, self._min_event_count))
        beliefs.extend(_region_path_risky_beliefs(state, event_records, self._min_importance, self._min_event_count))
        beliefs.extend(
            _aligner_requires_heart_beliefs(state, event_records, self._min_importance, self._min_event_count)
        )
        return beliefs


def summarize_artifact_store(artifact_store: ArtifactStore) -> ArtifactExperienceSummary:
    experience_records = _read_artifact_records(
        artifact_store.experience_file,
        ExperienceTraceRecord,
    )
    decision_records = _read_artifact_records(
        artifact_store.decision_file,
        ReviewDecisionRecord,
    )
    total_steps = max(
        max((record.step for record in experience_records), default=0),
        max((record.step for record in decision_records), default=0),
    )
    agent_id = 0
    if experience_records:
        agent_id = experience_records[-1].agent_id
    elif decision_records:
        agent_id = decision_records[-1].agent_id
    repeated_logs = _repeated_log_summaries(experience_records)
    repeated_triggers = _repeated_trigger_summaries(decision_records)
    policy_updates = sum(1 for record in decision_records if record.policy_updated)
    plan_updates = sum(1 for record in decision_records if record.plan_updated)
    scratchpad_updates = sum(1 for record in decision_records if record.scratchpad_updated)
    notable_successes = _notable_successes(decision_records, policy_updates, plan_updates, scratchpad_updates)
    notable_failures = _notable_failures(decision_records, repeated_logs, repeated_triggers)
    recommended_next_steps = _recommended_next_steps(decision_records, repeated_logs, repeated_triggers)
    return ArtifactExperienceSummary(
        agent_id=agent_id,
        total_steps=total_steps,
        total_reviews=len(decision_records),
        policy_updates=policy_updates,
        plan_updates=plan_updates,
        scratchpad_updates=scratchpad_updates,
        repeated_logs=repeated_logs,
        repeated_triggers=repeated_triggers,
        notable_successes=notable_successes,
        notable_failures=notable_failures,
        recommended_next_steps=recommended_next_steps,
    )


def _lane_contested_beliefs(
    state: MettagridState,
    event_records: list[EventMemoryRecord],
    min_importance: float,
    min_event_count: int,
) -> list[TacticalBelief]:
    return _regional_beliefs(
        state,
        event_records,
        min_importance=min_importance,
        min_event_count=min_event_count,
        belief_type="lane_contested",
        event_types={"enemy_seen", "junction_owner_changed", "region_unsafe"},
        summary_template="{region_key} is contested after repeated enemy pressure and ownership churn.",
        tag_suffixes={"contest", "enemy", "junction"},
        confidence_base=0.45,
    )


def _region_path_risky_beliefs(
    state: MettagridState,
    event_records: list[EventMemoryRecord],
    min_importance: float,
    min_event_count: int,
) -> list[TacticalBelief]:
    return _regional_beliefs(
        state,
        event_records,
        min_importance=min_importance,
        min_event_count=min_event_count,
        belief_type="region_path_risky",
        event_types={"path_blocked", "region_unsafe", "junction_not_reachable"},
        summary_template="{region_key} pathing is risky after repeated blocked or unsafe movement signals.",
        tag_suffixes={"path", "risky", "unsafe"},
        confidence_base=0.4,
    )


def _regional_beliefs(
    state: MettagridState,
    event_records: list[EventMemoryRecord],
    *,
    min_importance: float,
    min_event_count: int,
    belief_type: str,
    event_types: set[str],
    summary_template: str,
    tag_suffixes: set[str],
    confidence_base: float,
) -> list[TacticalBelief]:
    beliefs = []
    role = state.self_state.role or "unknown"
    for region_key, grouped in _group_region_events(event_records, event_types, min_importance).items():
        if len(grouped) < min_event_count:
            continue
        avg_importance = sum(record.importance for record in grouped) / len(grouped)
        beliefs.append(
            TacticalBelief(
                belief_type=belief_type,
                summary=summary_template.format(region_key=region_key),
                confidence=min(0.95, round(confidence_base + 0.15 * len(grouped) + 0.2 * avg_importance, 2)),
                evidence_ids=[record.record_id for record in grouped],
                tags=sorted({role, region_key, *tag_suffixes}),
                role_context=state.self_state.role,
                importance=min(1.0, round(avg_importance, 2)),
                region_id=region_key,
                location=grouped[-1].location,
            )
        )
    return beliefs


def _group_region_events(
    event_records: list[EventMemoryRecord],
    event_types: set[str],
    min_importance: float,
) -> defaultdict[str, list[EventMemoryRecord]]:
    grouped_events: defaultdict[str, list[EventMemoryRecord]] = defaultdict(list)
    for record in event_records:
        if record.event_type not in event_types or record.importance < min_importance:
            continue
        region_key = _region_key(record)
        if region_key is None:
            continue
        grouped_events[region_key].append(record)
    return grouped_events


def _aligner_requires_heart_beliefs(
    state: MettagridState,
    event_records: list[EventMemoryRecord],
    min_importance: float,
    min_event_count: int,
) -> list[TacticalBelief]:
    grouped = [
        record
        for record in event_records
        if record.event_type == "capture_failed_no_heart"
        and record.importance >= min_importance
        and record.role_context == "aligner"
    ]
    if len(grouped) < min_event_count:
        return []

    avg_importance = sum(record.importance for record in grouped) / len(grouped)
    confidence = min(0.98, round(0.5 + 0.1 * len(grouped) + 0.2 * avg_importance, 2))
    return [
        TacticalBelief(
            belief_type="aligner_requires_heart_before_commit",
            summary="Aligners should secure a heart before committing to neutral junction pressure.",
            confidence=confidence,
            evidence_ids=[record.record_id for record in grouped],
            tags=["aligner", "heart", "junction"],
            role_context="aligner",
            importance=min(1.0, round(avg_importance, 2)),
            location=grouped[-1].location,
        )
    ]


def _region_key(record: EventMemoryRecord) -> str | None:
    region_tags = [tag for tag in record.tags if tag.endswith(_REGION_SUFFIXES)]
    if region_tags:
        return region_tags[0]
    if record.region_id is not None:
        return record.region_id
    if record.location is None:
        return None
    return f"region@{record.location.x},{record.location.y}"


def _has_recent_duplicate(
    recent_records: list[MemoryRecord],
    belief: TacticalBelief,
    state: MettagridState,
) -> bool:
    for record in recent_records:
        if not isinstance(record, BeliefMemoryRecord):
            continue
        if record.belief_type != belief.belief_type:
            continue
        if record.role_context != belief.role_context:
            continue
        if record.region_id != belief.region_id:
            continue
        if record.step is None or state.step is None:
            return True
        if state.step - record.step <= _RECENT_BELIEF_WINDOW:
            return True
    return False


def _read_artifact_records(path: Path | None, model_type: type[_RecordT]) -> list[_RecordT]:
    if path is None or not path.exists():
        return []
    return [model_type.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _repeated_log_summaries(experience_records: list[ExperienceTraceRecord]) -> list[str]:
    log_counter = Counter()
    for record in experience_records:
        for item in record.logs:
            log_counter[item] += 1
    return [f"{message} x{count}" for message, count in log_counter.most_common(5) if count >= 3]


def _repeated_trigger_summaries(decision_records: list[ReviewDecisionRecord]) -> list[str]:
    trigger_counter = Counter(record.trigger_name for record in decision_records if record.trigger_name)
    return [f"{trigger} x{count}" for trigger, count in trigger_counter.items() if count >= 2][:5]


def _notable_successes(
    decision_records: list[ReviewDecisionRecord],
    policy_updates: int,
    plan_updates: int,
    scratchpad_updates: int,
) -> list[str]:
    successes = []
    if policy_updates:
        successes.append(f"Accepted {policy_updates} live policy rewrite(s).")
    if plan_updates:
        successes.append(f"Updated plan.md {plan_updates} time(s).")
    if scratchpad_updates:
        successes.append(f"Updated memory.md {scratchpad_updates} time(s).")
    reviewed_triggers = sorted({record.trigger_name for record in decision_records if record.trigger_name})
    if reviewed_triggers:
        successes.append("Observed runtime reviews for " + ", ".join(reviewed_triggers[:4]) + ".")
    return successes


def _notable_failures(
    decision_records: list[ReviewDecisionRecord],
    repeated_logs: list[str],
    repeated_triggers: list[str],
) -> list[str]:
    failures = []
    if repeated_logs:
        failures.append("Repeated runtime logs suggest the same local issue kept resurfacing.")
    if repeated_triggers:
        failures.append("The same review trigger fired multiple times without fully resolving the behavior.")
    if decision_records and not any(record.policy_updated for record in decision_records):
        failures.append("Reviews ran, but none of them changed main.py.")
    return failures


def _recommended_next_steps(
    decision_records: list[ReviewDecisionRecord],
    repeated_logs: list[str],
    repeated_triggers: list[str],
) -> list[str]:
    next_steps = []
    if repeated_logs:
        next_steps.append("Promote the repeated runtime log into an earlier sdk.log review trigger.")
    if repeated_triggers:
        next_steps.append("Rewrite main.py or helper selection sooner so the same trigger does not repeat.")
    if decision_records and not any(record.plan_updated for record in decision_records):
        next_steps.append("Teach the reviewer to update plan.md when the strategy changes.")
    return next_steps
