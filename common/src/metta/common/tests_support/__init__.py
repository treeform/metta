"""Lazy re-exports.

Eager re-exports forced every consumer (e.g. app_backend, which only wants
`docker_client_fixture`) to drag in `run_tool`, which transitively imports
`metta.rl.system_config` and breaks slimmer Python envs that do not ship
`metta/`. PEP 562 `__getattr__` keeps the public API intact while loading
each submodule on first access.
"""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .fixtures import docker_client_fixture
    from .pytest_shard import pytest_collection_modifyitems
    from .run_tool import RunToolResult, run_tool_in_process
    from .schema_isolation_functions import isolated_test_schema_uri

__all__ = [
    "docker_client_fixture",
    "pytest_collection_modifyitems",
    "isolated_test_schema_uri",
    "RunToolResult",
    "run_tool_in_process",
]

_LAZY_ATTRS = {
    "docker_client_fixture": ".fixtures",
    "pytest_collection_modifyitems": ".pytest_shard",
    "isolated_test_schema_uri": ".schema_isolation_functions",
    "RunToolResult": ".run_tool",
    "run_tool_in_process": ".run_tool",
}


def __getattr__(name: str) -> object:
    if name in _LAZY_ATTRS:
        return getattr(import_module(_LAZY_ATTRS[name], __name__), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
