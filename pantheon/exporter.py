from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from cog_cognition.analysis.trajectory import TrajectoryReport, analyze_cogsguard_policy
from pydantic import BaseModel, Field

from cogames.cli.policy import parse_policy_spec

_REPO_SENTINEL = "pnpm-workspace.yaml"
_DEFAULT_BUNDLE_TITLE = "Pantheon Trajectory Bank"
_DEFAULT_BUNDLE_DESCRIPTION = (
    "Replay-mined motif stories exported from trajectory analysis. These records explain control outcomes "
    "above aggregate scores and can seed future retrieval or supervised learning."
)
_HALL_ORDER = {"fame": 0, "same": 1, "lame": 2}
_CONTROL_MARGIN = 1_000.0
_ROLE_FIELDS = ("aligner", "miner", "scrambler", "scout")
_SLUG_RE = re.compile(r"[^a-z0-9]+")


class PantheonTrajectory(BaseModel):
    map_name: str | None = None
    role: str | None = None
    objective: str | None = None
    outcome: str | None = None
    duration_ticks: int | None = None


class PantheonBeat(BaseModel):
    label: str
    summary: str
    tick: int | None = None


class PantheonEvidence(BaseModel):
    label: str
    detail: str


class PantheonStory(BaseModel):
    story_id: str
    hall: Literal["fame", "same", "lame"]
    title: str
    motif: str
    summary: str
    policy: str
    run_id: str | None = None
    episode_id: str | None = None
    replay_url: str | None = None
    source: str = "trajectory_analysis"
    tags: list[str] = Field(default_factory=list)
    trajectory: PantheonTrajectory | None = None
    beats: list[PantheonBeat] = Field(default_factory=list)
    evidence: list[PantheonEvidence] = Field(default_factory=list)
    learning_targets: list[str] = Field(default_factory=list)
    created_at: str


class PantheonStoryBundle(BaseModel):
    title: str = _DEFAULT_BUNDLE_TITLE
    description: str = _DEFAULT_BUNDLE_DESCRIPTION
    stories: list[PantheonStory] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _PatternTemplate:
    key: str
    needle: str
    title: str
    motif: str
    objective: str
    learning_targets: tuple[str, ...]


_PATTERN_TEMPLATES = (
    _PatternTemplate(
        key="resource-bank-stall",
        needle="The late game is stagnating",
        title="Resource Bank Stall",
        motif="A macro loop that keeps banking resources after control growth has already flattened out.",
        objective="unlock-conversion",
        learning_targets=("economy conversion", "heart throughput", "pressure budgeting"),
    ),
    _PatternTemplate(
        key="overcommitted-opening",
        needle="Opening pressure is overcommitted",
        title="Overcommitted Aligner Opening",
        motif="An opening that buys pressure roles before the heart economy is ready to sustain them.",
        objective="stabilize-opening",
        learning_targets=("opening role mix", "pressure budgeting", "early deposits"),
    ),
    _PatternTemplate(
        key="low-conversion-heart-spend",
        needle="Heart-to-control efficiency is low",
        title="Low-Conversion Heart Spend",
        motif="Hearts are being spent, but each spend is yielding too little durable control.",
        objective="raise-heart-conversion",
        learning_targets=("alignment throughput", "heart conversion", "target depth"),
    ),
    _PatternTemplate(
        key="target-churn",
        needle="Target pursuit is churning",
        title="Target Churn",
        motif="Agents keep switching or abandoning targets before pressure can compound into control.",
        objective="stabilize-targets",
        learning_targets=("target commitment", "path stability", "approach discipline"),
    ),
    _PatternTemplate(
        key="scramble-gap",
        needle="Far enemy junctions are being discovered",
        title="Uncapitalized Scramble Window",
        motif=(
            "The team sees high-leverage enemy junctions but does not convert that map knowledge "
            "into scramble pressure."
        ),
        objective="activate-scramble",
        learning_targets=("scramble timing", "map conversion", "outer-lane pressure"),
    ),
    _PatternTemplate(
        key="coherent-control-loop",
        needle="Trajectory looks coherent",
        title="Coherent Control Loop",
        motif=(
            "A trajectory that converts early economy into hearts and sustained control without a visible phase break."
        ),
        objective="expand-and-convert",
        learning_targets=("control conversion", "frontier expansion", "closing discipline"),
    ),
)
_DEFAULT_PATTERN_BY_HALL = {
    "fame": _PatternTemplate(
        key="control-advantage",
        needle="",
        title="Control Advantage Conversion",
        motif="A winning control loop that keeps conversion pressure ahead of the enemy hold curve.",
        objective="hold-lead",
        learning_targets=("control conversion", "lane hold", "closing discipline"),
    ),
    "same": _PatternTemplate(
        key="balanced-trade",
        needle="",
        title="Balanced Control Trade",
        motif="A stable trajectory that keeps pace with the opponent but never opens a decisive conversion edge.",
        objective="break-symmetry",
        learning_targets=("lane differentiation", "finishing pressure", "tempo shifts"),
    ),
    "lame": _PatternTemplate(
        key="control-deficit",
        needle="",
        title="Control Deficit Spiral",
        motif=(
            "A losing control loop where the team falls behind the enemy hold curve and never recovers enough pressure."
        ),
        objective="recover-control",
        learning_targets=("economy conversion", "scramble pressure", "macro recovery"),
    ),
}


def build_pantheon_bundle(
    reports: list[TrajectoryReport],
    *,
    title: str = _DEFAULT_BUNDLE_TITLE,
    description: str = _DEFAULT_BUNDLE_DESCRIPTION,
    generated_at: str | None = None,
) -> PantheonStoryBundle:
    created_at = generated_at or _isoformat_utc(datetime.now(UTC))
    stories: list[PantheonStory] = []
    used_story_ids: set[str] = set()
    for report in reports:
        stories.append(_story_from_report(report, created_at=created_at, used_story_ids=used_story_ids))
    return PantheonStoryBundle(
        title=title,
        description=description,
        stories=_sorted_stories(stories),
    )


def write_pantheon_bundle(
    bundle: PantheonStoryBundle,
    output_root: Path,
    *,
    merge_existing: bool = False,
) -> Path:
    output_root.mkdir(parents=True, exist_ok=True)
    target_path = output_root / "stories.json"
    merged_bundle = bundle
    if merge_existing and target_path.is_file():
        existing_bundle = PantheonStoryBundle.model_validate(json.loads(target_path.read_text(encoding="utf-8")))
        merged_bundle = _merge_story_bundles(existing_bundle, bundle)
    target_path.write_text(
        json.dumps(merged_bundle.model_dump(mode="json"), indent=2) + "\n",
        encoding="utf-8",
    )
    return target_path


def _story_from_report(
    report: TrajectoryReport,
    *,
    created_at: str,
    used_story_ids: set[str],
) -> PantheonStory:
    hall = _classify_report(report)
    pattern = _select_pattern(report, hall=hall)
    story_id = _unique_story_id(_base_story_id(report), used_story_ids=used_story_ids)
    return PantheonStory(
        story_id=story_id,
        hall=hall,
        title=pattern.title,
        motif=pattern.motif,
        summary=_story_summary(report),
        policy=report.policy_name,
        run_id=_run_id(report),
        episode_id=f"{report.mission_name}-seed-{report.seed}",
        source="trajectory_analysis",
        tags=[hall, report.mission_name, pattern.key],
        trajectory=PantheonTrajectory(
            map_name=report.mission_name,
            role=_dominant_role(report),
            objective=pattern.objective,
            outcome=hall,
            duration_ticks=report.steps,
        ),
        beats=_trajectory_beats(report),
        evidence=_trajectory_evidence(report, pattern=pattern),
        learning_targets=_learning_targets(report, hall=hall, pattern=pattern),
        created_at=created_at,
    )


def _merge_story_bundles(existing: PantheonStoryBundle, new: PantheonStoryBundle) -> PantheonStoryBundle:
    stories_by_id = {story.story_id: story for story in existing.stories}
    for story in new.stories:
        stories_by_id[story.story_id] = story
    return PantheonStoryBundle(
        title=new.title,
        description=new.description,
        stories=_sorted_stories(list(stories_by_id.values())),
    )


def _sorted_stories(stories: list[PantheonStory]) -> list[PantheonStory]:
    return sorted(
        stories,
        key=lambda story: (
            _HALL_ORDER[story.hall],
            story.policy,
            story.story_id,
        ),
    )


def _classify_report(report: TrajectoryReport) -> Literal["fame", "same", "lame"]:
    if (
        report.avg_reward_per_agent < 0
        or report.final_enemy_aligned_junction_held > report.final_aligned_junction_held + _CONTROL_MARGIN
    ):
        return "lame"
    if (
        report.avg_reward_per_agent > 0
        and report.final_aligned_junction_held > report.final_enemy_aligned_junction_held + _CONTROL_MARGIN
    ):
        return "fame"
    return "same"


def _select_pattern(
    report: TrajectoryReport,
    *,
    hall: Literal["fame", "same", "lame"],
) -> _PatternTemplate:
    for insight in report.insights:
        for pattern in _PATTERN_TEMPLATES:
            if pattern.needle and pattern.needle in insight:
                return pattern
    return _DEFAULT_PATTERN_BY_HALL[hall]


def _story_summary(report: TrajectoryReport) -> str:
    primary_insight = report.insights[0] if report.insights else "No major insight was extracted from the trajectory."
    return (
        f"{report.policy_name} on {report.mission_name} finished at "
        f"{report.final_aligned_junction_held:.0f} held control vs "
        f"{report.final_enemy_aligned_junction_held:.0f} enemy-held over {report.steps} ticks. "
        f"{primary_insight}"
    )


def _run_id(report: TrajectoryReport) -> str:
    return f"{_policy_identity_slug(report)}-{report.mission_name}-seed-{report.seed}"


def _dominant_role(report: TrajectoryReport) -> str:
    if not report.checkpoints:
        return "unknown"
    final_roles = report.checkpoints[-1].declared_roles
    role_counts = {role: getattr(final_roles, role) for role in _ROLE_FIELDS}
    dominant_role = max(role_counts, key=role_counts.__getitem__)
    return dominant_role if role_counts[dominant_role] > 0 else "unknown"


def _trajectory_beats(report: TrajectoryReport) -> list[PantheonBeat]:
    beats: list[PantheonBeat] = []
    if report.milestones.first_miner_gear_step is not None:
        beats.append(
            PantheonBeat(
                label="First miner gear",
                summary="The first miner loadout comes online and the economy loop becomes active.",
                tick=report.milestones.first_miner_gear_step,
            )
        )
    if report.milestones.first_heart_withdrawal_step is not None:
        beats.append(
            PantheonBeat(
                label="First heart withdrawal",
                summary="The team converts shared resources into the first scored heart tempo window.",
                tick=report.milestones.first_heart_withdrawal_step,
            )
        )
    if report.milestones.first_alignment_step is not None:
        beats.append(
            PantheonBeat(
                label="First alignment",
                summary="A first alignment lands and the control race becomes visible on the map.",
                tick=report.milestones.first_alignment_step,
            )
        )
    if report.plateau_step is not None:
        beats.append(
            PantheonBeat(
                label="Plateau reached",
                summary=(
                    "Held control reaches its final regime and later play mainly reinforces or leaks that position."
                ),
                tick=report.plateau_step,
            )
        )
    final_checkpoint = report.checkpoints[-1] if report.checkpoints else None
    if final_checkpoint is not None:
        beats.append(
            PantheonBeat(
                label="Final control state",
                summary=(
                    f"Closes at {final_checkpoint.aligned_junction_held:.0f} held control with "
                    f"{final_checkpoint.best_frontier_coverage} best frontier coverage."
                ),
                tick=final_checkpoint.step,
            )
        )
    return beats[:4]


def _trajectory_evidence(report: TrajectoryReport, *, pattern: _PatternTemplate) -> list[PantheonEvidence]:
    evidence = [
        PantheonEvidence(
            label="Outcome",
            detail=(
                f"Reward {report.avg_reward_per_agent:.2f}; held control {report.final_aligned_junction_held:.0f} "
                f"vs enemy {report.final_enemy_aligned_junction_held:.0f}."
            ),
        )
    ]
    final_checkpoint = report.checkpoints[-1] if report.checkpoints else None
    if final_checkpoint is not None:
        evidence.append(
            PantheonEvidence(
                label="Final checkpoint",
                detail=(
                    f"Pressure budget {final_checkpoint.pressure_budget}/{final_checkpoint.pressure_oversubscription}, "
                    f"heart spend efficiency {final_checkpoint.control_per_heart_spend:.1f}, "
                    f"frontier coverage {final_checkpoint.best_frontier_coverage}."
                ),
            )
        )
    if report.insights:
        evidence.append(PantheonEvidence(label=pattern.title, detail=report.insights[0]))
    if report.agent_motifs:
        motif = max(
            report.agent_motifs,
            key=lambda item: (
                item.target_abandonments,
                item.target_switches,
                item.role_switches,
                item.agent_id,
            ),
        )
        evidence.append(
            PantheonEvidence(
                label=f"Agent {motif.agent_id} motif",
                detail=(
                    f"Role {motif.declared_role}; target churn {motif.target_switches}/{motif.target_abandonments}; "
                    f"gearless stretch {motif.longest_gearless_stretch}."
                ),
            )
        )
    return evidence[:4]


def _learning_targets(
    report: TrajectoryReport,
    *,
    hall: Literal["fame", "same", "lame"],
    pattern: _PatternTemplate,
) -> list[str]:
    targets = list(pattern.learning_targets)
    if hall == "fame":
        targets.append("reuse winning macro")
    if hall == "same":
        targets.append("break symmetry")
    if hall == "lame":
        targets.append("recover control")
    for insight in report.insights:
        if "scramble" in insight.lower():
            targets.append("scramble timing")
        if "heart" in insight.lower():
            targets.append("heart throughput")
        if "target" in insight.lower():
            targets.append("target commitment")
    return _dedupe_strings(targets)


def _dedupe_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        normalized = value.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        ordered.append(normalized)
    return ordered


def _base_story_id(report: TrajectoryReport) -> str:
    policy_slug = _policy_identity_slug(report)
    mission_slug = _slug(report.mission_name)
    return f"{policy_slug}-{mission_slug}-{report.seed}"


def _policy_identity_slug(report: TrajectoryReport) -> str:
    policy_slug = _slug(report.policy_name)
    identity_hash = hashlib.sha1(report.policy_identity.encode("utf-8")).hexdigest()[:10]
    return f"{policy_slug}-{identity_hash}"


def _unique_story_id(base_story_id: str, *, used_story_ids: set[str]) -> str:
    candidate = base_story_id
    suffix = 2
    while candidate in used_story_ids:
        candidate = f"{base_story_id}-{suffix}"
        suffix += 1
    used_story_ids.add(candidate)
    return candidate


def _slug(value: str) -> str:
    return _SLUG_RE.sub("-", value.lower()).strip("-")


def _isoformat_utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _resolve_repo_root() -> Path | None:
    current = Path.cwd()
    while True:
        if (current / _REPO_SENTINEL).is_file():
            return current
        if current.parent == current:
            return None
        current = current.parent


def _default_output_root() -> Path:
    repo_root = _resolve_repo_root()
    if repo_root is None:
        return Path("outputs") / "pantheon"
    return repo_root / "outputs" / "pantheon"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export trajectory analysis into a Pantheon story bundle.")
    parser.add_argument("--mission", default="machina_1")
    parser.add_argument("--policy", action="append", required=True)
    parser.add_argument("--cogs", type=int, default=8)
    parser.add_argument("--steps", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sample-every", type=int, default=250)
    parser.add_argument("--max-action-time-ms", type=int, default=10_000)
    parser.add_argument("--output-root", type=Path, default=_default_output_root())
    parser.add_argument("--merge-existing", action="store_true")
    parser.add_argument("--generated-at")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    reports = [
        analyze_cogsguard_policy(
            mission_name=args.mission,
            policy_spec=parse_policy_spec(raw_policy).to_policy_spec(),
            cogs=args.cogs,
            steps=args.steps,
            seed=args.seed,
            sample_every=args.sample_every,
            max_action_time_ms=args.max_action_time_ms,
        )
        for raw_policy in args.policy
    ]
    bundle = build_pantheon_bundle(reports, generated_at=args.generated_at)
    output_path = write_pantheon_bundle(bundle, args.output_root, merge_existing=args.merge_existing)
    print(output_path)


if __name__ == "__main__":
    main()
