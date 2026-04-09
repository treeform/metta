import os
import subprocess
import sys
import tomllib

from metta.setup.components.base import SetupModule
from metta.setup.components.system_packages.bootstrap import version_ge
from metta.setup.registry import register_module
from metta.setup.utils import error, info, success


@register_module
class UvSetup(SetupModule):
    always_required = True
    description = "Python dependencies via uv sync"

    def dependencies(self) -> list[str]:
        return ["system"]

    def _get_installed_uv_version(self) -> str | None:
        """Parse version from `uv --version` output (e.g. 'uv 0.11.6 (...)')."""
        try:
            result = subprocess.run(["uv", "--version"], check=True, capture_output=True, text=True)
            return result.stdout.strip().split()[1]
        except (subprocess.CalledProcessError, FileNotFoundError, IndexError):
            return None

    def _get_required_uv_version(self) -> str | None:
        """Read minimum uv version from pyproject.toml [tool.uv] required-version."""
        pyproject = self.repo_root / "pyproject.toml"
        with open(pyproject, "rb") as f:
            data = tomllib.load(f)
        raw = data.get("tool", {}).get("uv", {}).get("required-version")
        if not raw:
            return None
        # Strip leading >=
        return raw.lstrip(">= ")

    def _version_sufficient(self) -> bool:
        installed = self._get_installed_uv_version()
        required = self._get_required_uv_version()
        if not required:
            return True
        return version_ge(installed, required)

    def check_installed(self) -> bool:
        if self._get_installed_uv_version() is None:
            error("uv is not installed. Please install it using `./install.sh`")
            sys.exit(1)
        return self._version_sufficient()

    def install(self, non_interactive: bool = False, force: bool = False) -> None:
        if not self._version_sufficient():
            installed = self._get_installed_uv_version()
            required = self._get_required_uv_version()
            info(f"uv {installed} is below required {required}, upgrading...")
            result = self.run_command(["uv", "self", "update"], capture_output=True, check=False)
            if result.returncode != 0:
                error(
                    f"uv self update failed (uv may have been installed via a package manager).\n"
                    f"  Please upgrade uv to >= {required} manually (e.g., 'brew upgrade uv')."
                )
                sys.exit(1)

        cmd = ["uv", "sync", "--all-packages"]
        cmd.extend(["--force-reinstall", "--no-cache"] if force else [])
        env = os.environ.copy()
        env["METTAGRID_FORCE_NIM_BUILD"] = "1"
        self.run_command(cmd, non_interactive=non_interactive, env=env, capture_output=False)
        success("Python dependencies installed")
