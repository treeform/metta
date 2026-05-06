from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query, Response

from vibeservatory.backend.dashboard_backend.local_package_bootstrap import ensure_repo_src_on_path
from vibeservatory.backend.dashboard_backend.static_surface import load_frontend_asset

TRAINBOARD_BASE_PATH = "/train-board"

TRAINBOARD_SRC_ROOT = ensure_repo_src_on_path("trainboard/src")

from metta.trainingboard.local.backend import server as trainboard_server  # noqa: E402


def create_trainboard_router() -> APIRouter:
    router = APIRouter(prefix=TRAINBOARD_BASE_PATH, tags=["trainboard"])

    @router.get("", include_in_schema=False)
    @router.get("/", include_in_schema=False)
    async def trainboard_index() -> Response:
        body, content_type = load_frontend_asset(
            frontend_root=trainboard_server.FRONTEND_ROOT,
            resolve_target=trainboard_server._resolve_frontend_target,
            base_path=TRAINBOARD_BASE_PATH,
            base_path_placeholder="__TRAINBOARD_BASE_PATH__",
            file_name="index.html",
            is_static=False,
        )
        return Response(content=body, media_type=content_type)

    @router.get("/static/{file_name:path}", include_in_schema=False)
    async def trainboard_static(file_name: str) -> Response:
        body, content_type = load_frontend_asset(
            frontend_root=trainboard_server.FRONTEND_ROOT,
            resolve_target=trainboard_server._resolve_frontend_target,
            base_path=TRAINBOARD_BASE_PATH,
            base_path_placeholder="__TRAINBOARD_BASE_PATH__",
            file_name=file_name,
            is_static=True,
        )
        return Response(content=body, media_type=content_type)

    @router.get("/api/health")
    async def trainboard_health() -> dict[str, bool]:
        return {"ok": True}

    @router.get("/api/v1/dashboard")
    async def trainboard_dashboard() -> dict[str, Any]:
        state_dir = Path(trainboard_server.DEFAULT_STATE_DIR).expanduser()
        return trainboard_server.build_dashboard_for_state_dir(state_dir)

    @router.get("/api/v1/task-ranking")
    async def trainboard_task_ranking(
        limit: int = Query(default=60, ge=0, le=1000),
        top_n: int = Query(default=10, ge=0, le=100),
    ) -> dict[str, Any]:
        state_dir = Path(trainboard_server.DEFAULT_STATE_DIR).expanduser()
        return trainboard_server.build_task_ranking_for_state_dir(
            state_dir,
            limit=limit,
            leaderboard_top_n=top_n,
        )

    @router.get("/api/v1/board")
    async def trainboard_board() -> dict[str, Any]:
        state_dir = Path(trainboard_server.DEFAULT_STATE_DIR).expanduser()
        return trainboard_server.build_board_payload_for_state_dir(state_dir)

    @router.get("/api/v1/pipeline-audit")
    async def trainboard_pipeline_audit() -> dict[str, Any]:
        return trainboard_server.build_pipeline_audit()

    @router.post("/api/v1/recompute")
    async def trainboard_recompute(_: dict[str, Any] | None = None) -> dict[str, Any]:
        state_dir = Path(trainboard_server.DEFAULT_STATE_DIR).expanduser()
        return trainboard_server.build_board_payload_for_state_dir(state_dir)

    return router
