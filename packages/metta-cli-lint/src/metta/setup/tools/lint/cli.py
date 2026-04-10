import shutil
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.progress import Progress, SpinnerColumn, TextColumn

from .output import error, get_console, info, success, warning
from .registry import get_file_linters, get_project_checks
from .types import FileLinter, FormatterResult, ProjectCheck
from .utils import check_pnpm_staleness, format_progress_message, resolve_target_files

app = typer.Typer(
    help="Code formatters",
    invoke_without_command=True,
)


@app.callback()
def cmd_lint(
    files: Annotated[Optional[list[str]], typer.Argument()] = None,
    staged: Annotated[bool, typer.Option("--staged", help="Only lint staged files")] = False,
    fix: Annotated[bool, typer.Option("--fix", help="Apply fixes automatically")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", help="Print total lint time")] = False,
    profile: Annotated[bool, typer.Option("--profile", help="Run sequentially and report per-runner timing")] = False,
    skip_project_checks: Annotated[
        bool, typer.Option("--skip-project-checks", help="Skip heavy project checks (pyright, import-linter, etc.)")
    ] = False,
    only_project_checks: Annotated[
        bool, typer.Option("--only-project-checks", help="Run only project checks (pyright, import-linter, etc.)")
    ] = False,
):
    """Run linting and formatting on code files.

    Examples:
        metta lint                                     # Check all files
        metta lint --fix                               # Autofix all files
        metta lint --staged --fix                      # Autofix staged files
        metta lint path/to/file1 path/to/file2 --fix   # Autofix specific files
    """
    start_time = time.perf_counter()
    is_full_run = not files and not staged

    file_linters = get_file_linters()

    if is_full_run:
        files_by_linter: dict[str, set[str]] = {}
        include_file_linters = not only_project_checks
        include_project_checks = not skip_project_checks
        all_runners: list[FileLinter | ProjectCheck] = []
        if include_file_linters:
            all_runners += file_linters
        if include_project_checks:
            all_runners += get_project_checks()
    else:
        target_files = resolve_target_files(files, staged)
        _fbl = defaultdict(set)
        for f in target_files:
            ext = Path(f).suffix.lower()
            for linter in file_linters:
                if ext in linter.extensions:
                    _fbl[linter.name].add(f)
        files_by_linter = dict(_fbl)
        all_runners = [fl for fl in file_linters if files_by_linter.get(fl.name)]
        if not all_runners:
            info("No matching files to lint.")
            if verbose:
                elapsed = time.perf_counter() - start_time
                info(f"Lint finished in {elapsed:.2f}s")
            return

    has_js_runners = any("pnpm" in runner.required_binaries for runner in all_runners if runner.required_binaries)
    if has_js_runners:
        stale_msg = check_pnpm_staleness()
        if stale_msg:
            error(f"{stale_msg}")
            raise typer.Exit(1)

    for runner in list(all_runners):
        if not runner.required_binaries:
            continue
        missing = [b for b in runner.required_binaries if shutil.which(b) is None]
        if missing:
            warning(f"Skipping {runner.name}: {', '.join(missing)} not found. Run: metta install")
            all_runners.remove(runner)
            files_by_linter.pop(runner.name, None)

    def run_one(runner: FileLinter | ProjectCheck) -> tuple[FormatterResult, float]:
        t0 = time.perf_counter()
        if isinstance(runner, FileLinter):
            result = runner.run(fix=fix, files=files_by_linter.get(runner.name, set()), is_full_run=is_full_run)
        else:
            result = runner.run(fix=fix)
        return result, time.perf_counter() - t0

    failed_formatters: list[tuple[str, str]] = []
    timings: list[tuple[str, float, bool]] = []
    action_word = "Formatting" if fix else "Checking"
    max_workers = 1 if profile else (len(all_runners) or 1)
    columns = (
        SpinnerColumn(style="cyan"),
        TextColumn("{task.description}", justify="left"),
    )

    with Progress(*columns, transient=not profile, console=get_console()) as progress:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {}
            for runner in all_runners:
                file_count = len(files_by_linter.get(runner.name, ())) or None
                desc = format_progress_message(runner.name, action_word, file_count, "blue")
                task_id = progress.add_task(desc, total=None, start=True)
                future = executor.submit(run_one, runner)
                futures[future] = (runner, task_id, file_count)

            for future in as_completed(futures):
                runner, task_id, planned_count = futures[future]
                result, elapsed = future.result()
                timings.append((runner.name, elapsed, result.success))
                if result.success:
                    if profile:
                        action = f"passed ({elapsed:.2f}s)"
                        done_desc = format_progress_message(runner.name, action, planned_count, "green")
                        progress.update(task_id, description=done_desc)
                        progress.stop_task(task_id)
                    else:
                        progress.remove_task(task_id)
                else:
                    processed = result.processed_files or planned_count
                    suffix = f" ({elapsed:.2f}s)" if profile else ""
                    final_action = ("Formatted" if fix else "Checked") + suffix
                    final_desc = format_progress_message(runner.name, final_action, processed, "red")
                    progress.update(task_id, description=final_desc)
                    progress.stop_task(task_id)
                    failed_formatters.append((runner.name, result.output))

    if profile:
        console = get_console()
        console.print("\n[bold]Profile results:[/]")
        for name, duration, ok in sorted(timings, key=lambda t: -t[1]):
            status = "[green]ok[/]" if ok else "[red]FAIL[/]"
            console.print(f"  {name:<30s} {duration:7.2f}s  {status}")
        total = sum(d for _, d, _ in timings)
        console.print(f"  {'Total (sequential)':<30s} {total:7.2f}s")

    if failed_formatters:
        error(f"Linting/formatting failed for: {', '.join(name for name, _ in failed_formatters)}")
        for formatter_name, output in failed_formatters:
            if output:
                typer.echo(f"\n[{formatter_name} output]\n{output}\n")
        raise typer.Exit(1)
    else:
        success("All formatting complete")

    if verbose or profile:
        elapsed = time.perf_counter() - start_time
        info(f"Lint finished in {elapsed:.2f}s")


def main() -> None:
    app()
