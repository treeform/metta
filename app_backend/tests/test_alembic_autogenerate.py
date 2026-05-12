"""Test that autogenerate produces no diffs against the Alembic baseline."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine
from sqlmodel import SQLModel

from metta.app_backend.models import (  # noqa: F401
    container_images,
    episodes,
    eval_task,
    job_request,
    k8s_events,
    players,
    policies,
    sweep,
    tournament,
    user_settings,
)
from metta.app_backend.models.prisma_readonly import PRISMA_TABLES
from metta.app_backend.v2 import models as v2_models  # noqa: F401
from metta.app_backend.v2 import social as v2_social  # noqa: F401


def _include_name(name, type_, parent_names):
    if type_ == "table":
        return name not in PRISMA_TABLES
    return True


def test_autogenerate_is_empty(db_context):
    """Verify ORM matches Alembic baseline — autogenerate should find no diffs."""
    engine = create_engine(db_context.replace("postgresql://", "postgresql+psycopg://", 1))
    with engine.connect() as conn:
        mc = MigrationContext.configure(conn, opts={"include_name": _include_name})
        diffs = compare_metadata(mc, SQLModel.metadata)

    if diffs:
        diff_lines = "\n".join(f"  {d}" for d in diffs)
        raise AssertionError(f"Autogenerate found diffs (ORM != Alembic baseline):\n{diff_lines}")
