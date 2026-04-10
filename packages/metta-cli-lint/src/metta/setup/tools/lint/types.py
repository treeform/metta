import subprocess
from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel

from .repo import get_repo_root


@dataclass
class FormatterResult:
    success: bool
    output: str = ""
    processed_files: int = 0


FileLinterRunner = Callable[[bool, set[str], bool], FormatterResult]
ProjectCheckRunner = Callable[[bool], FormatterResult]


class FileLinter(BaseModel):
    name: str
    check_cmds: tuple[tuple[str, ...], ...] = ()
    format_cmds: tuple[tuple[str, ...], ...] = ()
    extensions: tuple[str, ...] = ()
    runner: FileLinterRunner | None = None
    required_binaries: tuple[str, ...] = ()

    def run(self, fix: bool, files: set[str], is_full_run: bool) -> FormatterResult:
        if self.runner is not None:
            return self.runner(fix, files, is_full_run)
        commands = self.format_cmds if fix else self.check_cmds
        if not commands:
            return FormatterResult(success=True, processed_files=len(files))
        file_count = len(files)
        file_args = sorted(files)
        for base_cmd in commands:
            cmd = list(base_cmd) + file_args
            result = subprocess.run(
                cmd,
                cwd=get_repo_root(),
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                return FormatterResult(
                    success=False,
                    output=result.stderr + result.stdout,
                    processed_files=file_count,
                )
        return FormatterResult(success=True, processed_files=file_count)


class ProjectCheck(BaseModel):
    name: str
    check_cmd: tuple[str, ...] | None = None
    fix_cmd: tuple[str, ...] | None = None
    extensions: tuple[str, ...] = ()
    runner: ProjectCheckRunner | None = None
    required_binaries: tuple[str, ...] = ()

    def run(self, fix: bool) -> FormatterResult:
        if self.runner is not None:
            return self.runner(fix)
        assert self.check_cmd is not None
        cmd = list(self.fix_cmd) if fix and self.fix_cmd else list(self.check_cmd)
        result = subprocess.run(
            cmd,
            cwd=get_repo_root(),
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            return FormatterResult(
                success=False,
                output=result.stderr + result.stdout,
            )
        return FormatterResult(success=True)
