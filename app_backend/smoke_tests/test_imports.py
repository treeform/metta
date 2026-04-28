"""Bazel smoke test: exercise app_backend's full dep graph via @app_backend_pyenv.

Lives in a separate dir from app_backend/tests/ so it doesn't pick up that
tests/conftest.py, which requires Docker + testcontainers and is too heavy
for a Bazel sandbox check.
"""

# pyright: reportUnusedImport=false
import importlib
import unittest

from metta.app_backend.credential_tokens import (
    compare_tokens,
    generate_token_pair,
    generate_token_preview,
)
from metta.common.util.constants import PROD_STATS_SERVER_URI
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.runner.types import EpisodeJobSummary
from mettagrid.util.uri_resolvers.base import SchemeResolver


def _require(module_name: str) -> object:
    return importlib.import_module(module_name)


class TestBazelIntegration(unittest.TestCase):
    def test_external_deps_import(self):
        for mod in ("fastapi", "sqlmodel", "psycopg", "duckdb", "kopf", "kubernetes", "alembic"):
            self.assertIsNotNone(_require(mod))

    def test_intra_repo_deps_import(self):
        self.assertIsNotNone(PROD_STATS_SERVER_URI)
        self.assertTrue(callable(MettaGridConfig))
        self.assertTrue(callable(EpisodeJobSummary))
        self.assertTrue(callable(SchemeResolver))

    def test_app_backend_symbols(self):
        token, hashed = generate_token_pair()
        self.assertTrue(token.startswith("usr_"))
        self.assertNotEqual(token, hashed)
        self.assertTrue(compare_tokens(token, hashed))
        self.assertIn(token[:4], generate_token_preview(token))

    def test_app_backend_nested_packages(self):
        """Regression: ensure subpackages are importable (not just top-level)."""
        for mod in (
            "metta.app_backend.models.episodes",
            "metta.app_backend.models.policies",
            "metta.app_backend.models.tournament",
            "metta.app_backend.queries.episode_queries",
            "metta.app_backend.queries.policy_queries",
            "metta.app_backend.routes.stats_routes",
            "metta.app_backend.job_runner.episode_recording",
            "metta.app_backend.job_runner.event_processor",
            "metta.app_backend.tournament.referees.freeplay",
            "metta.app_backend.tournament.referees.four_score",
        ):
            self.assertIsNotNone(_require(mod))


if __name__ == "__main__":
    unittest.main()
