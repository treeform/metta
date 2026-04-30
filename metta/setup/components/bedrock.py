import os
import re
from pathlib import Path

from metta.common.util.constants import METTA_AWS_REGION
from metta.setup.components.base import SetupModule
from metta.setup.registry import register_module
from metta.setup.utils import info, success

BEDROCK_ENV_VARS: dict[str, str] = {
    "CLAUDE_CODE_USE_BEDROCK": "1",
    "AWS_REGION": METTA_AWS_REGION,
    "ANTHROPIC_MODEL": "us.anthropic.claude-opus-4-7",
    "ANTHROPIC_SMALL_FAST_MODEL": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
}

BEGIN_MARKER = "# >>> metta bedrock >>> (managed — do not edit)"
END_MARKER = "# <<< metta bedrock <<<"
LEGACY_HEADER = "# AWS Bedrock (Claude Code)"


def _find_shell_rc() -> Path | None:
    shell = os.environ.get("SHELL", "")
    if shell.endswith("zsh"):
        return Path(os.environ.get("ZDOTDIR", Path.home())) / ".zshrc"
    if shell.endswith("bash"):
        return Path.home() / ".bashrc"
    return None


def _render_block() -> str:
    lines = [BEGIN_MARKER]
    lines.extend(f"export {k}={v}" for k, v in BEDROCK_ENV_VARS.items())
    lines.append(END_MARKER)
    return "\n".join(lines) + "\n"


def _strip_managed_block(content: str) -> str:
    pattern = re.compile(
        rf"(?:^[ \t]*\n)?{re.escape(BEGIN_MARKER)}\n.*?{re.escape(END_MARKER)}\n?",
        re.DOTALL | re.MULTILINE,
    )
    return pattern.sub("", content)


def _strip_legacy_exports(content: str) -> str:
    managed_names = set(BEDROCK_ENV_VARS.keys())
    export_pattern = re.compile(r"^\s*export\s+([A-Z_][A-Z0-9_]*)=")
    out: list[str] = []
    for line in content.splitlines(keepends=True):
        body = line.rstrip("\n")
        if body.strip() == LEGACY_HEADER:
            continue
        if body.lstrip().startswith("#"):
            out.append(line)
            continue
        match = export_pattern.match(body)
        if match and match.group(1) in managed_names:
            continue
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "".join(out))


def _current_block_matches(content: str) -> bool:
    pattern = re.compile(
        rf"{re.escape(BEGIN_MARKER)}\n(.*?){re.escape(END_MARKER)}",
        re.DOTALL,
    )
    match = pattern.search(content)
    if not match:
        return False
    body_lines = [line.strip() for line in match.group(1).splitlines() if line.strip()]
    expected = [f"export {k}={v}" for k, v in BEDROCK_ENV_VARS.items()]
    return body_lines == expected


@register_module
class BedrockSetup(SetupModule):
    install_once = True
    description = "AWS Bedrock LLM access"

    def dependencies(self) -> list[str]:
        return ["aws"]

    def check_installed(self) -> bool:
        rc_file = _find_shell_rc()
        if rc_file is None:
            return False
        return _current_block_matches(rc_file.read_text())

    def install(self, non_interactive: bool = False, force: bool = False) -> None:
        if self.check_installed() and not force:
            success("Bedrock env vars already configured.")
            return

        rc_file = _find_shell_rc()
        if rc_file is None:
            info("No .zshrc or .bashrc found. Add these env vars manually:")
            for k, v in BEDROCK_ENV_VARS.items():
                info(f"  export {k}={v}")
            return

        original = rc_file.read_text()
        content = _strip_managed_block(original)
        content = _strip_legacy_exports(content)
        if content and not content.endswith("\n"):
            content += "\n"
        content += "\n" + _render_block()

        rc_file.write_text(content)
        success(f"Wrote managed Bedrock block to {rc_file}")
        info("Run `source " + str(rc_file) + "` or open a new shell to activate.")

    def check_connected_as(self) -> str | None:
        try:
            import boto3  # noqa: PLC0415

            client = boto3.client("bedrock", region_name=METTA_AWS_REGION)
            client.list_foundation_models(byOutputModality="TEXT")
            return METTA_AWS_REGION
        except Exception:
            return None

    @property
    def can_remediate_connected_status_with_install(self) -> bool:
        return True
