import os

from cogames.token_storage import TokenKind, load_token, save_token
from devops.runners.metta_constants import LOCAL_MACHINE_TOKEN
from metta.app_backend.clients.base_client import (
    BaseAppBackendClient,
    NotAuthenticatedError,
)
from metta.app_backend.clients.stats_client import StatsClient
from metta.common.util.constants import (
    DEV_STATS_SERVER_URI,
    OBSERVATORY_AUTH_SERVER_URL,
    PROD_STATS_SERVER_URI,
)
from metta.setup.components.base import SetupModule
from metta.setup.components.observatory_auth import (
    do_interactive_login_for_observatory_token,
    manual_observatory_login_command,
)
from metta.setup.registry import register_module
from metta.setup.utils import info, success, warning


@register_module
class ObservatoryKeySetup(SetupModule):
    install_once = True
    auth_server_url: str = OBSERVATORY_AUTH_SERVER_URL
    api_server_url: str = PROD_STATS_SERVER_URI

    @property
    def name(self) -> str:
        return "observatory-key"

    @property
    def description(self) -> str:
        return "Observatory auth key"

    def check_installed(self) -> bool:
        return load_token(token_kind=TokenKind.OBSERVATORY, server=self.api_server_url) is not None

    def install(self, non_interactive: bool = False, force: bool = False) -> None:
        info(f"Setting up Observatory authentication for {self.api_server_url}...")

        if os.environ.get("METTA_TEST_ENV") or os.environ.get("CI") or non_interactive:
            warning("Skipping Observatory interactive login in non-interactive/test/CI environment.")
            return

        if not do_interactive_login_for_observatory_token(
            login_server=self.auth_server_url,
            observatory_server=self.api_server_url,
            force=force,
        ):
            manual_command = manual_observatory_login_command(
                login_server=self.auth_server_url,
                observatory_server=self.api_server_url,
            )
            warning(f"""
                Observatory login failed. You can manually run:
                    {manual_command}
                """)
            return

        success(f"Observatory auth configured for {self.api_server_url}")

    def check_connected_as(self) -> str | None:
        try:
            with BaseAppBackendClient(self.api_server_url) as client:
                return client._validate_authenticated()
        except NotAuthenticatedError:
            return None

    @property
    def can_remediate_connected_status_with_install(self) -> bool:
        return True

    def to_config_settings(self) -> dict[str, str | None]:
        if self.check_installed():
            return {"stats_server_uri": self.api_server_url}
        return {"stats_server_uri": None}


@register_module
class ObservatoryKeyLocalSetup(SetupModule):
    install_once = True
    api_server_url: str = DEV_STATS_SERVER_URI

    @property
    def name(self) -> str:
        return "observatory-key-local"

    @property
    def description(self) -> str:
        return "Observatory local debug token"

    def check_installed(self) -> bool:
        return load_token(token_kind=TokenKind.OBSERVATORY, server=self.api_server_url) == LOCAL_MACHINE_TOKEN

    def install(self, non_interactive: bool = False, force: bool = False) -> None:
        _ = (non_interactive, force)
        info(f"Installing local Observatory debug token for {self.api_server_url}...")
        save_token(
            token_kind=TokenKind.OBSERVATORY,
            token=LOCAL_MACHINE_TOKEN,
            server=self.api_server_url,
        )
        print(f"\nToken saved for {self.api_server_url}")
        success(f"Observatory auth configured for {self.api_server_url}")

    def check_connected_as(self) -> str | None:
        try:
            StatsClient.create(self.api_server_url)
        except NotAuthenticatedError:
            return None
        return LOCAL_MACHINE_TOKEN

    @property
    def can_remediate_connected_status_with_install(self) -> bool:
        return True

    def to_config_settings(self) -> dict[str, str | None]:
        if self.check_installed():
            return {"stats_server_uri": self.api_server_url}
        return {"stats_server_uri": None}
