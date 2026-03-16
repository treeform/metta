from __future__ import annotations

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient


def create_test_client(*routers: APIRouter, base_url: str = "http://localhost") -> TestClient:
    app = FastAPI()
    for router in routers:
        app.include_router(router)
    return TestClient(app, base_url=base_url)
