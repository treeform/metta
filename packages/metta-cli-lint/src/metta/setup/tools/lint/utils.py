from pathlib import Path
from typing import Optional, Sequence

from .repo import get_repo_root, get_staged_files


def normalize_extensions(extensions: Sequence[str]) -> tuple[str, ...]:
    normalized = []
    for ext in extensions:
        normalized.append(ext if ext.startswith(".") else f".{ext}")
    return tuple(normalized)


def resolve_target_files(files: Optional[Sequence[str]], staged: bool) -> list[str]:
    repo_root = get_repo_root()
    normalized: list[str] = []
    seen: set[str] = set()
    if files is not None:
        raw_files = list(files)
    else:
        assert staged
        raw_files = [fname for status, fname in get_staged_files() if status[0] in ("M", "A", "R")]

    for raw in raw_files:
        if not raw:
            continue
        path = Path(raw)
        if path.is_absolute():
            try:
                path = path.relative_to(repo_root)
            except ValueError:
                path = path.resolve()
        rel = path.as_posix()
        if rel in seen:
            continue
        seen.add(rel)
        if not (repo_root / rel).exists():
            continue
        normalized.append(rel)
    return normalized


def collect_prettier_targets(
    extensions: Sequence[str],
    files: set[str],
    exclude_patterns: Sequence[str],
) -> list[str]:
    normalized_exts = normalize_extensions(extensions)
    repo_root = get_repo_root()
    candidates = []
    for candidate in sorted(files):
        if Path(candidate).suffix.lower() not in normalized_exts:
            continue
        if not (repo_root / candidate).exists():
            continue
        if exclude_patterns and any(pattern in candidate for pattern in exclude_patterns):
            continue
        candidates.append(candidate)
    return candidates


def check_pnpm_staleness() -> str | None:
    """Return a warning message if node_modules is stale relative to pnpm-lock.yaml, else None."""
    repo_root = get_repo_root()
    node_modules = repo_root / "node_modules"
    if not node_modules.exists():
        return "node_modules/ not found. Run: pnpm install"
    node_modules_mtime = node_modules.stat().st_mtime
    for lockfile in ("pnpm-lock.yaml", "package.json"):
        path = repo_root / lockfile
        if path.exists() and path.stat().st_mtime > node_modules_mtime:
            return f"{lockfile} is newer than node_modules/. Run: pnpm install"
    return None


def format_progress_message(formatter_name: str, action: str, file_count: int | None, color: str) -> str:
    suffix = f" {file_count} file(s)" if file_count else ""
    return f"[{color}]{formatter_name} • {action}{suffix}[/]"
