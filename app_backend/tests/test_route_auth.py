from fastapi import FastAPI
from fastapi.routing import APIRoute

from metta.app_backend.auth import get_route_auth_policy

FRAMEWORK_PATHS = {"/openapi.json", "/mcp"}


def _collect_routes(app: FastAPI) -> list[tuple[str, str, APIRoute]]:
    routes: list[tuple[str, str, APIRoute]] = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.path in FRAMEWORK_PATHS:
            continue
        for method in route.methods or []:
            routes.append((method, route.path, route))
    return routes


def test_all_routes_have_auth(test_app: FastAPI) -> None:
    missing: list[str] = []
    for method, path, route in _collect_routes(test_app):
        if get_route_auth_policy(route) is None:
            name = getattr(route.endpoint, "__name__", repr(route.endpoint))
            missing.append(f"{method} {path} ({name})")

    assert not missing, (
        "Routes without auth policy — add Depends(require_auth(...)), Depends(maybe_auth(...)), "
        "or Depends(no_auth()):\n" + "\n".join(f"  {r}" for r in missing)
    )
