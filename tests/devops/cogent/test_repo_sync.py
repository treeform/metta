from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_repo_sync_module():
    module_path = Path(__file__).resolve().parents[3] / "devops" / "cogent" / "repo-sync.py"
    cogent_dir = str(module_path.parent)
    if cogent_dir not in sys.path:
        sys.path.insert(0, cogent_dir)
    spec = importlib.util.spec_from_file_location("cogent_repo_sync", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_deploy_order_copies_credentials_before_runner() -> None:
    repo_sync = _load_repo_sync_module()

    deploy_files = repo_sync.DEPLOYED_FILES
    assert deploy_files.index("credentials.py") < deploy_files.index("agent-runner.py")
    assert deploy_files.index("github_auth.py") < deploy_files.index("agent-runner.py")
