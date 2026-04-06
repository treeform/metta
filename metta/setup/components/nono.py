import json
import platform
import shutil
from pathlib import Path

from metta.setup.components.base import SetupModule
from metta.setup.registry import register_module
from metta.setup.utils import info, success

NONO_PROFILE_NAME = "metta-cc"
NONO_PROFILE_DIR = Path.home() / ".config" / "nono" / "profiles"
NONO_PROFILE_PATH = NONO_PROFILE_DIR / f"{NONO_PROFILE_NAME}.json"

METTA_CC_PROFILE = {
    "extends": "claude-code",
    "meta": {"name": "metta-cc"},
    "security": {"groups": []},
    "workdir": {"access": "readwrite"},
    "filesystem": {
        "allow": [
            # FIXME - Slava-specific - my dotfiles link to this dir. Sorry!
            "$HOME/etc/dotfiles",
            # Claude Code symlinks to this dir. Not sure why nono doesn't provide it by default in claude-code profile.
            "$HOME/.local/share/claude",
            # Nothing sensitive here.
            "$HOME/.config/gh",
            # Mostly not sensitive, though `debug` dirs contains a bunch of logs.
            "$HOME/.local/share/graphite",
            # `~/.config/graphite/user_config` is sensitive... includes graphite's `authToken`.
            "$HOME/.config/graphite",
            # Not sensitive but malicious sandboxes could pollute it with harmful code.
            "$HOME/.cache/uv",
            # Necessary for some python tests and tools.
            "$HOME/.metta",
            # Necessary for some python tests.
            "$HOME/.sky",
            # FIXME - Dangerous but necessary for Claude Code over Bedrock.
            "$HOME/.aws",
        ],
        "allow_file": [
            # Usually not sensitive.
            "$HOME/.ssh/known_hosts"
        ],
        "read": [
            # Graphite installs `better-sqlite3` to this path.
            # I don't know if it can change in the future, and I have nothing else on my system under `.cache/pkg`
            # -- Slava
            "$HOME/.cache/pkg/7a70b6490d17beb6a8af398d153ed623da1a991bb24e1c8087ae00e4c0c3d1a7",
            # On macOS, this doesn't contain anything interesting, but some tools try to read it.
            "/home",
        ],
    },
    "policy": {"override_deny": ["$HOME/.aws", "$HOME/.ssh/known_hosts"]},
}


@register_module
class NonoSetup(SetupModule):
    install_once = True
    name = "nono"
    description = "nono macOS sandbox for isolated coding agent sessions"

    def _is_applicable(self) -> bool:
        return platform.system() == "Darwin"

    def check_installed(self) -> bool:
        if not shutil.which("nono"):
            return False
        if not NONO_PROFILE_PATH.exists():
            return False
        current = json.loads(NONO_PROFILE_PATH.read_text())
        return current == METTA_CC_PROFILE

    def install(self, non_interactive: bool = False, force: bool = False) -> None:
        if not shutil.which("nono"):
            info("Installing nono via Homebrew...")
            self.run_command(["brew", "install", "nono"])
            success("nono installed")

        NONO_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        NONO_PROFILE_PATH.write_text(json.dumps(METTA_CC_PROFILE, indent=2) + "\n")
        success(f"Wrote nono profile to {NONO_PROFILE_PATH}")
