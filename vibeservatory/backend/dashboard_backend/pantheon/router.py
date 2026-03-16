import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator

from metta.app_backend.route_logger import timed_http_handler
from vibeservatory.backend.dashboard_backend.auth import SoftmaxUser
from vibeservatory.backend.dashboard_backend.config import settings

_REPO_SENTINEL = "pnpm-workspace.yaml"
_HALL_ORDER = {"fame": 0, "same": 1, "lame": 2}
_DEFAULT_PANTHEON_TITLE = "Pantheon Trajectory Bank"
_DEFAULT_PANTHEON_DESCRIPTION = (
    "Replay-mined motifs grouped into fame, same, and lame so trajectory analysis can explain behavior above "
    "aggregate scores and seed future supervised or retrieval-based learning."
)
_LOG = logging.getLogger(__name__)


class PantheonHallCounts(BaseModel):
    fame: int = 0
    same: int = 0
    lame: int = 0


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
    source: str = "seeded"
    tags: list[str] = Field(default_factory=list)
    trajectory: PantheonTrajectory | None = None
    beats: list[PantheonBeat] = Field(default_factory=list)
    evidence: list[PantheonEvidence] = Field(default_factory=list)
    learning_targets: list[str] = Field(default_factory=list)
    created_at: str

    @field_validator("created_at")
    @classmethod
    def _validate_created_at(cls, value: str) -> str:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return _isoformat_utc(parsed)


class PantheonSummary(BaseModel):
    story_count: int
    hall_counts: PantheonHallCounts
    policy_count: int
    replay_linked_count: int
    trajectory_story_count: int
    learning_target_count: int


class PantheonStoriesResponse(BaseModel):
    generated_at: str
    title: str = _DEFAULT_PANTHEON_TITLE
    description: str = _DEFAULT_PANTHEON_DESCRIPTION
    summary: PantheonSummary
    source_root: str | None = None
    stories: list[PantheonStory] = Field(default_factory=list)


class PantheonStoryBundle(BaseModel):
    title: str | None = None
    description: str | None = None
    stories: list[dict[str, Any]] = Field(default_factory=list)


class PantheonBankSnapshot(BaseModel):
    title: str = _DEFAULT_PANTHEON_TITLE
    description: str = _DEFAULT_PANTHEON_DESCRIPTION
    source_root: str | None = None
    stories: list[PantheonStory] = Field(default_factory=list)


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


def _resolve_pantheon_root() -> Path | None:
    if settings.DASHBOARD_PANTHEON_ROOT:
        return Path(settings.DASHBOARD_PANTHEON_ROOT)
    return repo_root / "outputs" / "pantheon" if (repo_root := _resolve_repo_root()) is not None else None


def _seeded_pantheon_stories() -> list[PantheonStory]:
    return [
        PantheonStory(
            story_id="motif-junction-lock-001",
            hall="fame",
            title="Frozen Junction Hold",
            motif="A disciplined hold pattern that secures the junction while maintaining support routes.",
            summary=(
                "The policy kept two defenders in alternating positions, preserved movement tempo, "
                "and held control through final ticks."
            ),
            policy="glanky:v11",
            run_id="sample-fame-20260301",
            episode_id="episode-fame-17",
            replay_url="https://metta-ai.github.io/metta/mettascope/mettascope.html",
            source="seeded",
            tags=["junction-control", "coordination", "closing-discipline"],
            trajectory=PantheonTrajectory(
                map_name="frozen_junction",
                role="aligner",
                objective="junction-hold",
                outcome="win",
                duration_ticks=284,
            ),
            beats=[
                PantheonBeat(
                    label="Stabilize west lane",
                    summary="Two defenders alternated on the west approach without giving up support coverage.",
                    tick=34,
                ),
                PantheonBeat(
                    label="Close with rotation discipline",
                    summary="A support unit rotated late to preserve route pressure and prevent a back-cap.",
                    tick=172,
                ),
            ],
            evidence=[
                PantheonEvidence(
                    label="Control window",
                    detail="Held three junctions for 141 ticks after the first decisive flip.",
                ),
                PantheonEvidence(
                    label="Support continuity",
                    detail="No defender left the lane unsupported while the team converted the closeout.",
                ),
            ],
            learning_targets=["closing discipline", "support rotation"],
            created_at="2026-03-01T04:18:00Z",
        ),
        PantheonStory(
            story_id="motif-stall-loop-002",
            hall="lame",
            title="Resource Stall Loop",
            motif="Repeated cargo shuttling with low conversion and missed pressure windows.",
            summary=(
                "A miner/aligner pair cycled near home base for too long, producing low conversion "
                "and exposing the team to late scramble losses."
            ),
            policy="cranky:v5",
            run_id="sample-lame-20260301",
            episode_id="episode-lame-09",
            replay_url="https://metta-ai.github.io/metta/mettascope/mettascope.html",
            source="seeded",
            tags=["stall", "resource-loop", "timing-failure"],
            trajectory=PantheonTrajectory(
                map_name="ore_spine",
                role="miner",
                objective="economy-bootstrap",
                outcome="loss",
                duration_ticks=301,
            ),
            beats=[
                PantheonBeat(
                    label="Cargo loop forms",
                    summary=(
                        "A miner and aligner kept shuttling between home base and one extractor "
                        "without deposit pressure."
                    ),
                    tick=58,
                ),
                PantheonBeat(
                    label="Scramble punish lands",
                    summary="The stalled economy left the team exposed when the opponent opened a fast scramble lane.",
                    tick=204,
                ),
            ],
            evidence=[
                PantheonEvidence(
                    label="Missed timing",
                    detail=(
                        "Enemy pressure window opened while both local units stayed committed to low-value shuttling."
                    ),
                )
            ],
            learning_targets=["pressure windows", "conversion discipline"],
            created_at="2026-03-01T04:23:00Z",
        ),
        PantheonStory(
            story_id="motif-mirror-opener-003",
            hall="same",
            title="Mirror Opener Meta",
            motif="A high-frequency opener pattern common across multiple policies and seasons.",
            summary=(
                "Different policies independently converged on the same opening route and early role split. "
                "Useful as baseline behavior for supervised motif training."
            ),
            policy="multi-policy",
            run_id="sample-same-20260301",
            episode_id="episode-same-31",
            replay_url="https://metta-ai.github.io/metta/mettascope/mettascope.html",
            source="seeded",
            tags=["meta", "opener", "high-frequency"],
            trajectory=PantheonTrajectory(
                map_name="junction_mirror",
                role="multi-role",
                objective="opening-split",
                outcome="common-pattern",
                duration_ticks=112,
            ),
            beats=[
                PantheonBeat(
                    label="Shared opener appears",
                    summary=(
                        "Multiple policies independently converged on the same early lane split and extractor order."
                    ),
                    tick=19,
                )
            ],
            evidence=[
                PantheonEvidence(
                    label="Cross-policy recurrence",
                    detail=(
                        "Observed across multiple policies and seasons, making it a useful "
                        "baseline motif for comparison."
                    ),
                )
            ],
            learning_targets=["baseline opener", "policy comparison"],
            created_at="2026-03-01T04:27:00Z",
        ),
    ]


def _story_timestamp(created_at: str) -> float:
    normalized = created_at.replace("Z", "+00:00")
    return datetime.fromisoformat(normalized).timestamp()


def _sorted_stories(stories: list[PantheonStory]) -> list[PantheonStory]:
    return sorted(
        stories,
        key=lambda story: (
            _HALL_ORDER[story.hall],
            -_story_timestamp(story.created_at),
            story.story_id,
        ),
    )


def _story_files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    files: list[Path] = []
    stories_bundle = root / "stories.json"
    if stories_bundle.is_file():
        files.append(stories_bundle)

    stories_dir = root / "stories"
    if stories_dir.is_dir():
        files.extend(sorted(path for path in stories_dir.glob("*.json") if path.is_file()))
    return files


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _story_payloads(payload: Any, *, file_path: Path) -> tuple[list[dict[str, Any]], PantheonStoryBundle | None]:
    if isinstance(payload, list):
        if not all(isinstance(entry, dict) for entry in payload):
            raise ValueError(f"Pantheon story list must contain objects: {file_path}")
        return payload, None
    if not isinstance(payload, dict):
        raise ValueError(f"Pantheon story payload must be an object or list: {file_path}")
    if "stories" in payload or set(payload.keys()) <= {"title", "description"}:
        bundle = PantheonStoryBundle.model_validate(payload)
        if not all(isinstance(entry, dict) for entry in bundle.stories):
            raise ValueError(f"Pantheon stories field must contain objects: {file_path}")
        return bundle.stories, bundle

    return [payload], None


def _normalized_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _merge_bundle_metadata(snapshot: PantheonBankSnapshot, *, bundle: PantheonStoryBundle, file_path: Path) -> None:
    for field_name, default_value in (
        ("title", _DEFAULT_PANTHEON_TITLE),
        ("description", _DEFAULT_PANTHEON_DESCRIPTION),
    ):
        incoming_value = _normalized_optional_text(getattr(bundle, field_name))
        if incoming_value is None:
            continue
        current_value = getattr(snapshot, field_name)
        if current_value == default_value:
            setattr(snapshot, field_name, incoming_value)
            continue
        if current_value != incoming_value:
            _LOG.warning(
                "Ignoring conflicting Pantheon %s from %s; keeping %r over %r",
                field_name,
                file_path,
                current_value,
                incoming_value,
            )


def _load_file_backed_bank(root: Path) -> PantheonBankSnapshot:
    snapshot = PantheonBankSnapshot(source_root=str(root))
    for file_path in _story_files(root):
        try:
            payload = _read_json(file_path)
            story_payloads, bundle = _story_payloads(payload, file_path=file_path)
        except Exception as error:
            _LOG.warning("Skipping invalid Pantheon file %s: %s", file_path, error)
            continue

        if bundle is not None:
            _merge_bundle_metadata(snapshot, bundle=bundle, file_path=file_path)

        for story_index, raw_story in enumerate(story_payloads):
            story_payload = {**raw_story, "source": raw_story["source"] if "source" in raw_story else "filesystem"}
            try:
                snapshot.stories.append(PantheonStory.model_validate(story_payload))
            except Exception as error:
                _LOG.warning(
                    "Skipping invalid Pantheon story %s[%d]: %s",
                    file_path,
                    story_index,
                    error,
                )
    return snapshot


def _story_has_trajectory(story: PantheonStory) -> bool:
    return story.trajectory is not None or bool(story.beats) or bool(story.evidence)


def _summarize_stories(stories: list[PantheonStory]) -> PantheonSummary:
    hall_counts = PantheonHallCounts()
    replay_linked_count = 0
    trajectory_story_count = 0
    policies: set[str] = set()
    learning_targets: set[str] = set()
    for story in stories:
        if story.hall == "fame":
            hall_counts.fame += 1
        elif story.hall == "same":
            hall_counts.same += 1
        else:
            hall_counts.lame += 1
        if _normalized_optional_text(story.replay_url) is not None:
            replay_linked_count += 1
        if _story_has_trajectory(story):
            trajectory_story_count += 1
        policy = story.policy.strip()
        if policy:
            policies.add(policy)
        learning_targets.update(target.strip() for target in story.learning_targets if target.strip())
    return PantheonSummary(
        story_count=len(stories),
        hall_counts=hall_counts,
        policy_count=len(policies),
        replay_linked_count=replay_linked_count,
        trajectory_story_count=trajectory_story_count,
        learning_target_count=len(learning_targets),
    )


def load_pantheon_bank() -> PantheonBankSnapshot:
    pantheon_root = _resolve_pantheon_root()
    seeded = _sorted_stories(_seeded_pantheon_stories())
    if pantheon_root is None:
        return PantheonBankSnapshot(stories=seeded)

    snapshot = _load_file_backed_bank(pantheon_root)
    if snapshot.stories:
        snapshot.stories = _sorted_stories(snapshot.stories)
        return snapshot
    return PantheonBankSnapshot(source_root=str(pantheon_root), stories=seeded)


def create_pantheon_router() -> APIRouter:
    router = APIRouter(prefix="/pantheon/v1", tags=["pantheon"])

    @router.get("/stories")
    @timed_http_handler
    async def get_stories(user: SoftmaxUser) -> PantheonStoriesResponse:
        bank = load_pantheon_bank()
        return PantheonStoriesResponse(
            generated_at=_isoformat_utc(datetime.now(UTC)),
            title=bank.title,
            description=bank.description,
            summary=_summarize_stories(bank.stories),
            source_root=bank.source_root,
            stories=bank.stories,
        )

    return router
