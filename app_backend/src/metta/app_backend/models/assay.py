from datetime import UTC, datetime
from enum import Enum
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import TIMESTAMP, Column, ForeignKey, Index, Uuid, text
from sqlalchemy import Enum as SQLEnum
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from metta.app_backend.models.job_request import JobRequest
    from metta.app_backend.models.policies import PolicyVersion


class AssayStatus(str, Enum):
    pending = "pending"
    scanning = "scanning"
    completed = "completed"
    failed = "failed"


# --- Pydantic shapes for JSONB columns ---


class MissionSpec(BaseModel):
    mission_name: str
    env_config: dict[str, Any]  # fully resolved MettaGridConfig (cog count baked into num_agents)
    episodes_per_case: int = 3
    max_steps: int = 10000


class AxisScore(BaseModel):
    axis: str
    score: float  # normalized 0–1
    confirmed: bool  # False if too few episodes to be reliable


class DoctorNote(BaseModel):
    symptoms: list[str]
    prescriptions: list[str]


class MissionResult(BaseModel):
    mean_reward: float
    timeout_rate: float
    move_success: float


class AssayResult(BaseModel):
    axes: list[AxisScore]
    dominant_issue: str | None
    doctor_note: DoctorNote
    per_mission: dict[str, MissionResult]  # keyed by mission_name
    partial: bool
    episodes_used: int
    episodes_total: int


# --- SQLModel tables ---


class AssayRun(SQLModel, table=True):
    __tablename__ = "assay_runs"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_assay_runs_policy_version", "policy_version_id"),
        Index("idx_assay_runs_status", "status"),
        Index(
            "idx_assay_runs_dedup",
            text("policy_version_id"),
            text("COALESCE(compat_version, '')"),
            text("name"),
            unique=True,
            postgresql_where=text("status IN ('pending', 'scanning') AND name IS NOT NULL"),
        ),
    )

    id: UUID = Field(
        default_factory=uuid4, primary_key=True, sa_column_kwargs={"server_default": text("uuid_generate_v4()")}
    )
    policy_version_id: UUID = Field(
        sa_column=Column(Uuid, ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False)
    )
    user_id: str
    name: str | None = Field(default=None)  # optional label e.g. "cvc_evals"
    compat_version: str | None = Field(default=None)
    status: AssayStatus = Field(
        default=AssayStatus.scanning,
        sa_type=SQLEnum(AssayStatus, name="assay_status"),
        sa_column_kwargs={"server_default": text("'scanning'::assay_status")},
    )
    total_jobs: int = Field(default=0, sa_column_kwargs={"server_default": text("0")})
    completed_jobs: int = Field(default=0, sa_column_kwargs={"server_default": text("0")})
    failed_jobs: int = Field(default=0, sa_column_kwargs={"server_default": text("0")})
    error: str | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")},
        sa_type=TIMESTAMP(timezone=True),
    )
    started_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))
    completed_at: datetime | None = Field(default=None, sa_type=TIMESTAMP(timezone=True))

    policy_version: "PolicyVersion" = Relationship(back_populates="assay_runs")
    jobs: list["AssayJob"] = Relationship(back_populates="assay_run")


class AssayJob(SQLModel, table=True):
    __tablename__ = "assay_jobs"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_assay_jobs_run_id", "assay_run_id"),
        Index("idx_assay_jobs_job_id", "job_id"),
    )

    id: UUID = Field(
        default_factory=uuid4, primary_key=True, sa_column_kwargs={"server_default": text("uuid_generate_v4()")}
    )
    assay_run_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("assay_runs.id", ondelete="CASCADE"), nullable=False))
    job_id: UUID | None = Field(
        default=None,
        sa_column=Column(Uuid, ForeignKey("job_requests.id", ondelete="SET NULL"), nullable=True),
    )
    mission_name: str

    assay_run: AssayRun = Relationship(back_populates="jobs")
    job: "JobRequest" = Relationship()
