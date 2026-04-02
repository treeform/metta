from __future__ import annotations

import os
import sys
from pathlib import Path

from pydantic import BaseModel

from metta.setup.components.base import SetupModule, SetupModuleStatus
from metta.setup.registry import register_module
from metta.setup.utils import info, success

SOFTMAX_PLUGINS_REPO = "https://github.com/Metta-AI/softmax-plugins.git"
DEFAULT_CHECKOUT_PATH = "~/repos/softmax-plugins"


class CodexMarketplaceStatus(BaseModel):
    installed: bool
    state: str
    detail: str | None = None
    current: str | None = None
    expected: str | None = None
    can_update: bool
    plugins: list[str]
    marketplace_path: str


@register_module
class CodexPluginsSetup(SetupModule):
    install_once = True
    name = "codex-plugins"
    description = "Global Codex softmax-plugins marketplace"

    def get_configuration_options(self) -> dict[str, tuple[str, str]]:
        return {
            "checkout_path": (
                DEFAULT_CHECKOUT_PATH,
                "Where the shared softmax-plugins checkout should live.",
            )
        }

    def check_installed(self) -> bool:
        if os.environ.get("METTA_TEST_ENV") or os.environ.get("CI"):
            return True

        checkout = self._checkout_dir()
        if not (checkout / ".git").is_dir():
            return False
        if not self._marketplace_script(checkout).is_file():
            return False
        return self._shared_status(checkout).installed

    def install(self, non_interactive: bool = False, force: bool = False) -> None:
        self._non_interactive = non_interactive
        if os.environ.get("METTA_TEST_ENV") or os.environ.get("CI"):
            info("Skipping Codex marketplace installation in test/CI environment.")
            return

        checkout = self._checkout_dir()
        checkout_existed = checkout.exists()
        if checkout_existed and not (checkout / ".git").is_dir():
            raise RuntimeError(f"{checkout} exists but is not a git checkout.")

        if not checkout_existed:
            info(f"Cloning softmax-plugins into {checkout}...")
            checkout.parent.mkdir(parents=True, exist_ok=True)
            self.run_command(
                ["git", "clone", SOFTMAX_PLUGINS_REPO, str(checkout)],
                capture_output=False,
                non_interactive=non_interactive,
            )
        else:
            info("softmax-plugins repo already cloned.")

        script = self._marketplace_script(checkout)
        if not script.is_file():
            raise RuntimeError(f"softmax-plugins checkout at {checkout} does not provide scripts/codex_marketplace.py.")

        command = "update" if force and checkout_existed else "install"
        self.run_command(
            [sys.executable, str(script), command],
            capture_output=False,
            non_interactive=non_interactive,
        )
        success("Configured Codex softmax-plugins marketplace.")

    def get_status(self) -> SetupModuleStatus:
        if os.environ.get("METTA_TEST_ENV") or os.environ.get("CI"):
            return SetupModuleStatus(
                installed=True,
                connected_as="test-env",
                expected=None,
                state="OK",
                detail="Skipped in test/CI environment.",
            )

        checkout = self._checkout_dir()
        if not (checkout / ".git").is_dir():
            return SetupModuleStatus(
                installed=False,
                connected_as=None,
                expected=None,
                state="NOT INSTALLED",
                detail=f"{checkout} is missing",
            )

        script = self._marketplace_script(checkout)
        if not script.is_file():
            return SetupModuleStatus(
                installed=False,
                connected_as=None,
                expected=None,
                state="BROKEN",
                detail=f"{script} is missing",
            )

        status = self._shared_status(checkout)
        return SetupModuleStatus(
            installed=status.installed,
            connected_as=status.current,
            expected=status.expected,
            state=status.state,
            detail=status.detail,
        )

    def can_remediate_status_with_install(self, status: SetupModuleStatus) -> bool:
        return not status.installed or status.state in {"BROKEN", "STALE"}

    def _checkout_dir(self) -> Path:
        return Path(self.get_setting("checkout_path", DEFAULT_CHECKOUT_PATH)).expanduser()

    def _marketplace_script(self, checkout: Path) -> Path:
        return checkout / "scripts" / "codex_marketplace.py"

    def _shared_status(self, checkout: Path) -> CodexMarketplaceStatus:
        result = self.run_command(
            [sys.executable, str(self._marketplace_script(checkout)), "status"],
            capture_output=True,
            non_interactive=self._non_interactive,
        )
        return CodexMarketplaceStatus.model_validate_json(result.stdout)
