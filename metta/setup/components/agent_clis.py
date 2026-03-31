import os
import platform
import shutil
from pathlib import Path

from metta.setup.components.base import SetupModule
from metta.setup.registry import register_module
from metta.setup.utils import info, success

NODE_SETUP_URL = "https://deb.nodesource.com/setup_22.x"
CLI_PACKAGES = ["@anthropic-ai/claude-code@latest", "@openai/codex@latest"]


@register_module
class AgentClisSetup(SetupModule):
    install_once = True

    @property
    def name(self) -> str:
        return "agent-clis"

    @property
    def description(self) -> str:
        return "Agent CLIs (Codex and Claude Code)"

    def dependencies(self) -> list[str]:
        return ["system"]

    def check_installed(self) -> bool:
        return all(shutil.which(cmd) for cmd in ("claude", "codex"))

    def install(self, non_interactive: bool = False, force: bool = False) -> None:
        self._non_interactive = non_interactive

        if platform.system() != "Linux":
            info("Agent CLI setup is only supported on Debian/Ubuntu-style Linux hosts. Skipping...")
            return

        if os.environ.get("METTA_TEST_ENV") or os.environ.get("CI"):
            info("Skipping agent CLI installation in test/CI environment.")
            return

        npm_path = shutil.which("npm")

        if not shutil.which("node") or not npm_path:
            if not shutil.which("apt-get"):
                raise RuntimeError("Bootstrapping agent CLIs requires apt-get on Debian/Ubuntu-style Linux hosts.")
            sudo_prefix = self._get_sudo_prefix()
            apt_sudo_prefix = [*sudo_prefix, "-E"] if sudo_prefix else []
            shell_sudo_prefix = "sudo -E " if sudo_prefix else ""
            info("Installing Node.js 22 for agent CLIs...")
            self.run_command(
                [*apt_sudo_prefix, "apt-get", "update"],
                capture_output=False,
            )
            self.run_command(
                [*apt_sudo_prefix, "apt-get", "install", "-y", "ca-certificates", "curl", "gnupg"],
                capture_output=False,
            )
            self.run_command(
                ["bash", "-lc", f"curl -fsSL {NODE_SETUP_URL} | {shell_sudo_prefix}bash -"],
                capture_output=False,
            )
            self.run_command(
                [*apt_sudo_prefix, "apt-get", "install", "-y", "nodejs"],
                capture_output=False,
            )
            npm_path = shutil.which("npm") or "npm"

        if not self._is_user_managed_executable(npm_path):
            self._configure_user_npm_prefix(npm_path)

        npm_install_cmd = [npm_path, "install", "-g", *CLI_PACKAGES]

        info("Installing Codex and Claude Code CLIs...")
        self.run_command(
            npm_install_cmd,
            capture_output=False,
        )
        success("Codex and Claude Code CLIs installed.")

    def _get_sudo_prefix(self) -> list[str]:
        if os.geteuid() == 0:
            return []
        if shutil.which("sudo"):
            return ["sudo"]
        raise RuntimeError("Agent CLI setup requires root or sudo on Linux hosts.")

    def _is_user_managed_executable(self, executable: str) -> bool:
        executable_path = Path(executable).expanduser()
        try:
            executable_path = executable_path.resolve()
        except OSError:
            pass
        home = Path.home().expanduser()
        try:
            home = home.resolve()
        except OSError:
            pass
        return executable_path == home or home in executable_path.parents

    def _configure_user_npm_prefix(self, npm_path: str) -> None:
        user_prefix = Path.home() / ".local"
        user_prefix.mkdir(parents=True, exist_ok=True)
        self.run_command(
            [npm_path, "config", "set", "prefix", str(user_prefix)],
            capture_output=False,
        )
