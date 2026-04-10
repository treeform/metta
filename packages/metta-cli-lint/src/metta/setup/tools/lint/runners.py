import subprocess
from pathlib import Path
from typing import Iterable, Sequence

from .repo import get_repo_root
from .types import FileLinterRunner, FormatterResult, ProjectCheckRunner
from .utils import collect_prettier_targets, normalize_extensions


def make_cpp_runner() -> ProjectCheckRunner:
    def _runner(fix: bool) -> FormatterResult:
        repo_root = get_repo_root()
        mettagrid_dir = repo_root / "packages" / "mettagrid"

        cpp_extensions = (".c", ".h", ".cpp", ".hpp")
        target_dirs = ["cpp/src", "cpp/include", "tests", "benchmarks"]
        cpp_files: list[str] = []

        for target_dir in target_dirs:
            dir_path = mettagrid_dir / target_dir
            if not dir_path.exists():
                continue
            for ext in cpp_extensions:
                cpp_files.extend(str(f) for f in dir_path.rglob(f"*{ext}"))

        if not cpp_files:
            return FormatterResult(success=True, processed_files=0)

        if fix:
            cmd = ["clang-format", "-i", "-style=file", *cpp_files]
        else:
            cmd = ["clang-format", "--dry-run", "--Werror", "-style=file", *cpp_files]

        result = subprocess.run(
            cmd,
            cwd=mettagrid_dir,
            check=False,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            return FormatterResult(
                success=False,
                output=result.stderr + result.stdout,
                processed_files=len(cpp_files),
            )

        return FormatterResult(success=True, processed_files=len(cpp_files))

    return _runner


def make_prettier_runner(
    *,
    extensions: Sequence[str],
    exclude_patterns: Sequence[str] = (),
) -> FileLinterRunner:
    normalized_exts = normalize_extensions(extensions)

    def _runner(fix: bool, files: set[str], is_full_run: bool = False) -> FormatterResult:
        mode_arg = "--write" if fix else "--check"

        if is_full_run:
            globs = [f"**/*{ext}" for ext in normalized_exts]
            negations = [f"!**{pat}**" if pat.startswith("/") else f"!{pat}**" for pat in exclude_patterns]
            cmd = [
                "pnpm",
                "exec",
                "prettier",
                "--log-level",
                "warn",
                "--no-error-on-unmatched-pattern",
                mode_arg,
                *globs,
                *negations,
            ]
            result = subprocess.run(cmd, cwd=get_repo_root(), check=False, capture_output=True, text=True)
            if result.returncode != 0:
                return FormatterResult(success=False, output=result.stderr + result.stdout)
            return FormatterResult(success=True)

        targets = collect_prettier_targets(extensions, files, exclude_patterns)
        if not targets:
            return FormatterResult(success=True, processed_files=0)

        def _chunked(items: Sequence[str], size: int) -> Iterable[Sequence[str]]:
            for start in range(0, len(items), size):
                yield items[start : start + size]

        processed = len(targets)
        for chunk in _chunked(targets, 100):
            cmd = ["pnpm", "exec", "prettier", "--log-level", "warn", mode_arg, *chunk]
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
                    processed_files=processed,
                )

        return FormatterResult(success=True, processed_files=processed)

    return _runner


def make_turbo_js_runner(
    extensions: Sequence[str],
) -> FileLinterRunner:
    def _runner(fix: bool, files: set[str], is_full_run: bool = False) -> FormatterResult:
        repo_root = get_repo_root()
        normalized_exts = normalize_extensions(extensions)

        if is_full_run:
            task = "format" if fix else "lint"
            cmd = ["pnpm", "exec", "turbo", task]
        elif files:
            targets = [f for f in files if Path(f).suffix.lower() in normalized_exts]
            if not targets:
                return FormatterResult(success=True, processed_files=0)
            mode_arg = "--write" if fix else "--check"
            cmd = ["pnpm", "exec", "prettier", "--log-level", "warn", mode_arg, *targets]
        else:
            return FormatterResult(success=True, processed_files=0)

        result = subprocess.run(
            cmd,
            cwd=repo_root,
            check=False,
            capture_output=True,
            text=True,
        )
        file_count = len(files) if files else 0
        if result.returncode != 0:
            return FormatterResult(
                success=False,
                output=result.stderr + result.stdout,
                processed_files=file_count,
            )
        return FormatterResult(success=True, processed_files=file_count)

    return _runner
