import os
from enum import Enum


class ShellType(str, Enum):
    claude = "claude"
    shell = "shell"

    def get_command(self) -> list[str]:
        if self == ShellType.claude:
            return ["claude"]
        elif self == ShellType.shell:
            shell_path = os.environ.get("SHELL", "/bin/bash")
            return [shell_path]
        else:
            raise ValueError(f"Unknown shell type: {self}")
