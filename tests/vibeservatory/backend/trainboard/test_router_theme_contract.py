from __future__ import annotations

import inspect

from tests.vibeservatory.backend.helpers import create_test_client
from vibeservatory.backend.dashboard_backend.trainboard.router import create_trainboard_router


def test_trainboard_index_serves_theme_bootstrap_contract() -> None:
    client = create_test_client(create_trainboard_router())

    response = client.get("/train-board")

    assert response.status_code == 200
    assert 'params.get("theme")' in response.text
    assert 'setAttribute("data-theme", theme)' in response.text
    assert 'removeAttribute("data-theme")' in response.text
    assert ':root[data-theme="dark"]' in response.text
    assert "@media (prefers-color-scheme: dark)" in response.text
    assert ":root:not([data-theme])" in response.text
    assert "--focus-summary-bg-start" in response.text
    assert "--focus-summary-bg-end" in response.text
    assert (
        "background: linear-gradient(180deg, var(--focus-summary-bg-start), var(--focus-summary-bg-end));"
        in response.text
    )


def test_trainboard_task_ranking_rejects_invalid_query_contract() -> None:
    client = create_test_client(create_trainboard_router())

    response = client.get("/train-board/api/v1/task-ranking?limit=not-an-int")

    assert response.status_code == 422


def test_trainboard_blocking_api_handlers_run_off_event_loop() -> None:
    router = create_trainboard_router()
    endpoints = {route.path: route.endpoint for route in router.routes}

    for path in (
        "/train-board/api/v1/dashboard",
        "/train-board/api/v1/task-ranking",
        "/train-board/api/v1/board",
        "/train-board/api/v1/pipeline-audit",
        "/train-board/api/v1/recompute",
    ):
        assert not inspect.iscoroutinefunction(endpoints[path])
