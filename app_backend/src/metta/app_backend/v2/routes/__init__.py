from __future__ import annotations

from fastapi import APIRouter

from metta.app_backend.v2.routes.catalog import router as catalog_router
from metta.app_backend.v2.routes.competition_events import router as competition_events_router
from metta.app_backend.v2.routes.divisions import router as divisions_router
from metta.app_backend.v2.routes.episode_requests import router as episode_requests_router
from metta.app_backend.v2.routes.league_policy_memberships import router as league_policy_memberships_router
from metta.app_backend.v2.routes.leagues import router as leagues_router
from metta.app_backend.v2.routes.posts import router as posts_router
from metta.app_backend.v2.routes.rounds import router as rounds_router
from metta.app_backend.v2.routes.system import router as system_router


def create_v2_router() -> APIRouter:
    router = APIRouter(prefix="/v2", tags=["v2"])
    for subrouter in (
        system_router,
        catalog_router,
        leagues_router,
        divisions_router,
        competition_events_router,
        league_policy_memberships_router,
        episode_requests_router,
        rounds_router,
        posts_router,
    ):
        router.include_router(subrouter)
    return router
