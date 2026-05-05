from __future__ import annotations

from pydantic import BaseModel, Field
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession

SCHEMA_TABLE_NAMES = [
    "games",
    "mods",
    "mod_env_configs",
    "leagues",
    "divisions",
    "league_submissions",
    "league_policy_memberships",
    "competition_events",
    "rounds",
    "round_results",
    "policy_pools",
    "policy_pool_entries",
    "episode_requests",
    "episode_request_policies",
    "players",
    "policy_versions",
    "mettagrid_env_configs",
    "job_requests",
    "episode_jobs",
    "episodes",
    "posts",
]


class V2SchemaColumn(BaseModel):
    name: str
    type: str
    nullable: bool
    default: str | None = None
    pk: int | None = None


class V2SchemaForeignKey(BaseModel):
    from_column: str = Field(alias="from")
    to: str
    table: str
    optional: bool

    model_config = {"populate_by_name": True}


class V2SchemaTable(BaseModel):
    name: str
    row_count: int | None = None
    columns: list[V2SchemaColumn]
    foreign_keys: list[V2SchemaForeignKey]


class V2SchemaResponse(BaseModel):
    tables: list[V2SchemaTable]


def _load_schema_sync(conn: Connection, include_counts: bool) -> V2SchemaResponse:
    inspector = inspect(conn)
    available_tables = set(inspector.get_table_names())
    tables: list[V2SchemaTable] = []

    for table_name in SCHEMA_TABLE_NAMES:
        if table_name not in available_tables:
            continue

        columns = inspector.get_columns(table_name)
        pk_columns = inspector.get_pk_constraint(table_name).get("constrained_columns") or []
        pk_positions = {column_name: index + 1 for index, column_name in enumerate(pk_columns)}
        nullable_by_column = {column["name"]: bool(column.get("nullable", True)) for column in columns}

        table_columns = [
            V2SchemaColumn(
                name=str(column["name"]),
                type=str(column["type"]),
                nullable=bool(column.get("nullable", True)),
                default=None if column.get("default") is None else str(column["default"]),
                pk=pk_positions.get(str(column["name"])),
            )
            for column in columns
        ]

        foreign_keys: list[V2SchemaForeignKey] = []
        for fk in inspector.get_foreign_keys(table_name):
            referred_table = fk.get("referred_table")
            constrained_columns = fk.get("constrained_columns") or []
            referred_columns = fk.get("referred_columns") or []
            for from_column, to_column in zip(constrained_columns, referred_columns, strict=False):
                foreign_keys.append(
                    V2SchemaForeignKey.model_validate(
                        {
                            "from": str(from_column),
                            "to": str(to_column),
                            "table": str(referred_table),
                            "optional": nullable_by_column.get(str(from_column), True),
                        }
                    )
                )

        row_count: int | None = None
        if include_counts:
            row_count = int(conn.execute(text(f'SELECT COUNT(*) FROM "{table_name}"')).scalar_one())
        tables.append(
            V2SchemaTable(
                name=table_name,
                row_count=row_count,
                columns=table_columns,
                foreign_keys=foreign_keys,
            )
        )

    return V2SchemaResponse(tables=tables)


async def load_schema(session: AsyncSession, include_counts: bool = False) -> V2SchemaResponse:
    connection = await session.connection()
    return await connection.run_sync(lambda conn: _load_schema_sync(conn, include_counts))
