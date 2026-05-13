from __future__ import annotations

import sys
from importlib.machinery import PathFinder
from importlib.util import module_from_spec
from pathlib import Path

_PACKAGE_NAME = __name__
_CURRENT_FILE = Path(__file__).resolve()
_CURRENT_PACKAGE_DIR = _CURRENT_FILE.parent

_MIGRATION_MESSAGE = """
The in-repo `cogames_agents` policy package has moved out of `Metta-AI/metta`.

Old imports such as:
  cogames_agents.policy.nim_agents.agents.NlankyAgentsMultiPolicy
  cogames_agents.policy.nim_agents.agents.ThinkyAgentsMultiPolicy

and old policy shorthands such as `nlanky` and `thinky` now belong to the
`Metta-AI/agent-policies` repository:
  git@github.com:Metta-AI/agent-policies.git

Look there for:
  policies/symbolic/cogsguard/cogames-agents
  tools/packaging/cogames-agents-legacy

`metta` no longer vendors these policy sources or installs them as part of the
default workspace. Install/use the external policy repo when you need these
scripted policies.
""".strip()


def _external_sys_path() -> list[str]:
    result: list[str] = []
    for entry in sys.path:
        resolved_entry = Path(entry or ".").resolve()
        if (resolved_entry / _PACKAGE_NAME).resolve() == _CURRENT_PACKAGE_DIR:
            continue
        result.append(entry)
    return result


def _load_external_package() -> object | None:
    spec = PathFinder.find_spec(_PACKAGE_NAME, _external_sys_path())
    if spec is None or spec.loader is None:
        return None
    if spec.origin is not None and Path(spec.origin).resolve() == _CURRENT_FILE:
        return None
    if spec.submodule_search_locations is None:
        return None
    if PathFinder.find_spec(f"{_PACKAGE_NAME}.policy", list(spec.submodule_search_locations)) is None:
        return None

    module = module_from_spec(spec)
    sys.modules[_PACKAGE_NAME] = module
    spec.loader.exec_module(module)
    return module


_external_package = _load_external_package()
if _external_package is None:
    raise ImportError(_MIGRATION_MESSAGE)

globals().update(_external_package.__dict__)
