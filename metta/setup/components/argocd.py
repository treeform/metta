import os
import shutil

from metta.common.util.constants import METTA_ARGOCD_SERVER
from metta.setup.components.base import SetupModule
from metta.setup.registry import register_module
from metta.setup.saved_settings import get_saved_settings
from metta.setup.utils import info, success


@register_module
class ArgocdSetup(SetupModule):
    install_once = True

    @property
    def description(self) -> str:
        return "ArgoCD GitOps deployment"

    def dependencies(self) -> list[str]:
        return ["system"]

    def check_installed(self) -> bool:
        if not shutil.which("argocd"):
            return False
        return self.check_connected_as() is not None

    def check_connected_as(self) -> str | None:
        if not shutil.which("argocd"):
            return None
        result = self.run_command(["argocd", "account", "get-user-info", "--grpc-web"], check=False)
        if result.returncode != 0:
            return None
        # Output is "Logged In: true\nUsername: user@example.com\n..." when logged in,
        # or "Logged In: false\n" when not.
        fields: dict[str, str] = {}
        for line in result.stdout.splitlines():
            if ":" in line:
                key, _, value = line.partition(":")
                fields[key.strip()] = value.strip()
        if fields.get("Logged In") != "true":
            return None
        issuer = fields.get("Issuer", "")
        if METTA_ARGOCD_SERVER in issuer:
            return METTA_ARGOCD_SERVER
        return issuer or METTA_ARGOCD_SERVER

    @property
    def can_remediate_connected_status_with_install(self) -> bool:
        return get_saved_settings().user_type.is_softmax

    def install(self, non_interactive: bool = False, force: bool = False) -> None:
        if not get_saved_settings().user_type.is_softmax:
            info("ArgoCD login is only supported for Softmax users. Skipping...")
            return

        if os.environ.get("METTA_TEST_ENV") or os.environ.get("CI") or non_interactive:
            info("ArgoCD login requires interactive SSO. Skipping in non-interactive mode.")
            return

        connected = self.check_connected_as()
        if connected and not force:
            success(f"Already logged in to {METTA_ARGOCD_SERVER} as {connected}")
            return

        info(f"Logging in to ArgoCD at {METTA_ARGOCD_SERVER} via SSO...")
        self.run_command(
            ["argocd", "login", METTA_ARGOCD_SERVER, "--sso", "--grpc-web"],
            capture_output=False,
        )
        success("ArgoCD login complete")
