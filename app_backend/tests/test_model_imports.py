import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    "module_name",
    [
        "metta.app_backend.job_runner.coworld_image_publisher",
        "metta.app_backend.models.assay",
        "metta.app_backend.models.tournament",
    ],
)
def test_model_import_configures_mappers(module_name: str) -> None:
    code = f"from sqlalchemy.orm import configure_mappers; import {module_name}; configure_mappers()"

    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([*sys.path, env.get("PYTHONPATH", "")])
    subprocess.run([sys.executable, "-c", code], check=True, env=env)
