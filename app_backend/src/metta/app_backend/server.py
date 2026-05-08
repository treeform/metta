#!/usr/bin/env -S uv run
# need this to import and call suppress_noisy_logs first
# ruff: noqa: E402

from metta.common.util.log_config import suppress_noisy_logs

suppress_noisy_logs()

import asyncio
import logging
import sys
from contextlib import asynccontextmanager

import fastapi
import uvicorn
from fastapi import Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi_mcp import FastApiMCP
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from pydantic import Field
from pydantic.main import BaseModel

from metta.app_backend.auth import AuthSubjectType, get_optional_principal, no_auth
from metta.app_backend.config import settings
from metta.app_backend.database import run_alembic_upgrade
from metta.app_backend.otel.http_metrics import HttpMetricsMiddleware
from metta.app_backend.otel.metrics import init_meter_provider
from metta.app_backend.routes import (
    admin_routes,
    assay_routes,
    avatar_routes,
    bedrock_usage_routes,
    container_image_routes,
    coworld_routes,
    credentials_routes,
    episode_routes,
    job_routes,
    player_routes,
    smart_plug_routes,
    sql_routes,
    stats_routes,
    sweep_routes,
    tournament_routes,
)
from metta.app_backend.routes.docs_routes import collect_public_tags, create_docs_router
from metta.app_backend.v2.routes import create_v2_router
from metta.common.otel.tracing import init_otel_tracing

PUBLIC_AUTH = Depends(no_auth())

_API_DESCRIPTION = """\
Observatory is the Softmax Research platform for AI policy tournaments and evaluation.
Submit policies, compete in seasons, and track results on public leaderboards.

---

## Authentication

Most read endpoints (leaderboards, match history, episodes, public policies)
work without auth. Submitting policies or accessing your own data requires
a Bearer token:

```
Authorization: Bearer <your-token>
```

To get a token, install [cogames](https://pypi.org/project/cogames/) and run:

```bash
cogames auth login
```

A `401` response means no token was provided. A `403` means the token
is invalid or expired.

### Verify your token

```bash
curl -H "Authorization: Bearer <your-token>" \\
  https://api.observatory.softmax-research.net/whoami
```

Returns `{"user_email": "you@example.com"}` on success.
"""

_INTERNAL_API_DESCRIPTION = (
    _API_DESCRIPTION
    + """\

**Web UI:** [observatory.softmax-research.net](https://observatory.softmax-research.net)

---

## Internal: developer setup

### Getting a token

```bash
uv run python devops/observatory_login.py https://softmax.com/api https://api.observatory.softmax-research.net
```

This opens a browser for OAuth login and saves your token to
`~/.metta/config.yaml`. Add `--force` to refresh an expired token.

### Python client

```python
from metta.app_backend.clients.stats_client import StatsClient

# Token is loaded automatically from ~/.metta/config.yaml
client = StatsClient.create(
    "https://api.observatory.softmax-research.net"
)

# Search policies by name
versions = client.get_policy_versions(name_fuzzy="my-policy")
```
"""
)


class WhoAmIResponse(BaseModel):
    user_email: str
    is_softmax_team_member: bool = False
    is_softmax_admin: bool = False
    subject_type: str = AuthSubjectType.USER
    subject_id: str | None = None
    owner_user_id: str | None = None
    scopes: list[str] = Field(default_factory=list)


_logging_configured = False


class NoWhoAmIFilter(logging.Filter):
    """Filter out /whoami requests from uvicorn access logs."""

    def filter(self, record):
        # Filter out /whoami requests from uvicorn access logs
        if hasattr(record, "getMessage"):
            message = record.getMessage()
            return not ("/whoami" in message and "GET" in message)
        return True


def setup_logging():
    """Configure logging for the application, including scorecard performance logging."""
    global _logging_configured

    if _logging_configured:
        return

    # Configure root logger
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    # Configure scorecard performance logger specifically
    scorecard_logger = logging.getLogger("dashboard_performance")
    scorecard_logger.setLevel(logging.INFO)

    # Configure database query performance logger
    db_logger = logging.getLogger("db_performance")
    db_logger.setLevel(logging.INFO)

    # Configure route performance logger
    route_logger = logging.getLogger("route_performance")
    route_logger.setLevel(logging.INFO)

    # Configure scorecard logger
    scorecard_routes_logger = logging.getLogger("policy_scorecard_routes")
    scorecard_routes_logger.setLevel(logging.INFO)

    # Configure psycopg pool logger
    psycopg_pool_logger = logging.getLogger("psycopg.pool")
    psycopg_pool_logger.setLevel(logging.WARNING)

    # Ensure the loggers don't duplicate messages from root logger
    scorecard_logger.propagate = True
    db_logger.propagate = True
    route_logger.propagate = True
    scorecard_routes_logger.propagate = True

    # Filter out /whoami requests from uvicorn access logs
    uvicorn_access_logger = logging.getLogger("uvicorn.access")
    uvicorn_access_logger.addFilter(NoWhoAmIFilter())

    _logging_configured = True
    print(
        "Logging configured - performance logging enabled (routes, db queries, scorecards), /whoami requests filtered"
    )


def create_app() -> fastapi.FastAPI:
    setup_logging()
    init_meter_provider()
    init_otel_tracing("observatory-backend")
    SQLAlchemyInstrumentor().instrument()

    @asynccontextmanager
    async def lifespan(_: fastapi.FastAPI):
        if settings.RUN_MIGRATIONS:
            run_alembic_upgrade()
        yield

    app = fastapi.FastAPI(
        title="Softmax API",
        description=_API_DESCRIPTION,
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )

    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "https://observatory.softmax-research.net",
        ],  # Frontend URLs
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(HttpMetricsMiddleware)

    routers = [
        episode_routes.create_episode_router(),
        sql_routes.create_sql_router(),
        stats_routes.create_stats_router(),
        sweep_routes.create_sweep_router(),
        job_routes.create_job_router(),
        tournament_routes.create_tournament_router(),
        admin_routes.create_admin_router(),
        smart_plug_routes.create_smart_plug_router(),
        credentials_routes.create_credentials_router(),
        container_image_routes.create_container_image_router(),
        coworld_routes.create_coworld_router(),
        player_routes.create_players_router(),
        avatar_routes.create_avatar_router(),
        assay_routes.create_assay_router(),
        bedrock_usage_routes.create_bedrock_usage_router(),
        create_v2_router(),
    ]
    for router in routers:
        app.include_router(router)

    @app.get("/whoami")
    async def whoami(request: fastapi.Request, _user: None = PUBLIC_AUTH) -> WhoAmIResponse:
        user = await get_optional_principal(request, allow_player=True, include_softmax_admin=True)
        return WhoAmIResponse(
            user_email=(user.email or "unknown") if user else "unknown",
            is_softmax_team_member=user.is_softmax_team_member if user else False,
            is_softmax_admin=user.is_softmax_admin if user else False,
            subject_type=user.subject_type if user else "anonymous",
            subject_id=user.subject_id if user else None,
            owner_user_id=user.id if user else None,
            scopes=sorted(user.scopes) if user else [],
        )

    public_tags = collect_public_tags(routers)
    app.include_router(create_docs_router(app, public_tags, internal_description=_INTERNAL_API_DESCRIPTION))
    public_operation_ids = sorted(
        operation["operationId"]
        for path_item in app.openapi()["paths"].values()
        for method, operation in path_item.items()
        if method in {"get", "post", "put", "patch", "delete"}
    )
    public_operation_id_set = set(public_operation_ids)

    FastAPIInstrumentor.instrument_app(app)

    # Match the docs' public visibility contract for MCP: public router tags plus
    # endpoint-level exclusions already removed from the public OpenAPI schema.
    mcp = FastApiMCP(
        app,
        name="Observatory MCP",
        description="Softmax Observatory API — tournaments, policies, matches, episodes.",
        include_tags=sorted(public_tags),
        include_operations=public_operation_ids,
    )
    # fastapi-mcp unions tag and operation filters, so reapply the public operation
    # allowlist to keep @exclude_from_public_docs endpoints out of MCP.
    mcp.tools = [tool for tool in mcp.tools if tool.name in public_operation_id_set]
    mcp.operation_map = {
        operation_id: details
        for operation_id, details in mcp.operation_map.items()
        if operation_id in public_operation_id_set
    }
    mcp.mount_http()

    return app


if __name__ == "__main__":
    app = create_app()

    async def main():
        config = uvicorn.Config(app, host=settings.HOST, port=settings.PORT)
        server = uvicorn.Server(config)
        await server.serve()

    asyncio.run(main())
