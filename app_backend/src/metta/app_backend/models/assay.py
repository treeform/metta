from datetime import UTC, datetime
from enum import Enum
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from pydantic import BaseModel
from pydantic import Field as PydanticField
from sqlalchemy import TIMESTAMP, Column, ForeignKey, Index, Uuid, text
from sqlalchemy import Enum as SQLEnum
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from metta.app_backend.models.job_request import JobRequest
    from metta.app_backend.models.policies import PolicyVersion


class AssayStatus(str, Enum):
    pending = "pending"
    completed = "completed"
    failed = "failed"


# --- Pydantic shapes ---


class MissionSpec(BaseModel):
    mission_name: str = PydanticField(min_length=1)
    env_config: dict[str, Any]  # fully resolved MettaGridConfig (cog count baked into num_agents)
    num_episodes: int = PydanticField(default=3, gt=0)
    max_steps: int = PydanticField(default=10000, gt=0)


# --- SQLModel tables ---


class _AssayRunFields(SQLModel):
    """Shared fields for AssayRun and its request model.

    Plain Pydantic fields only — no sa_column, no ForeignKey.
    The ORM table adds the SA column metadata itself.
    """

    policy_version_id: UUID
    name: str | None = Field(default=None)
    compat_version: str | None = Field(default=None)


class AssayRun(_AssayRunFields, table=True):
    __tablename__ = "assay_runs"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_assay_runs_policy_version", "policy_version_id"),
        Index("idx_assay_runs_user_created", "user_id", text("created_at DESC")),
        Index("idx_assay_runs_status", "status"),
        Index(
            "idx_assay_runs_dedup",
            text("policy_version_id"),
            text("COALESCE(compat_version, '')"),
            text("name"),
            unique=True,
            postgresql_where=text("status = 'pending' AND name IS NOT NULL"),
        ),
    )

    id: UUID = Field(
        default_factory=uuid4, primary_key=True, sa_column_kwargs={"server_default": text("uuid_generate_v4()")}
    )
    policy_version_id: UUID = Field(  # type: ignore[assignment]
        sa_column=Column(Uuid, ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False)
    )
    user_id: str
    status: AssayStatus = Field(
        default=AssayStatus.pending,
        sa_type=SQLEnum(AssayStatus, name="assay_status"),
        sa_column_kwargs={"server_default": text("'pending'::assay_status")},
    )
    total_jobs: int = Field(default=0, sa_column_kwargs={"server_default": text("0")})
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
