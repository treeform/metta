from __future__ import annotations

import fcntl
import logging
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from torch.utils.cpp_extension import _get_build_directory, load

logger = logging.getLogger(__name__)

_STALE_LOCK_MAX_AGE_SEC = 15 * 60


@contextmanager
def _host_build_lock(name: str):
    build_dir = Path(_get_build_directory(name, verbose=False))
    build_dir.mkdir(parents=True, exist_ok=True)
    lock_path = build_dir / f"{name}.host.lock"
    with lock_path.open("w") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)


def _maybe_clear_stale_lock(name: str) -> None:
    build_dir = Path(_get_build_directory(name, verbose=False))
    lock_path = build_dir / "lock"
    if not lock_path.exists():
        return

    extension_path = build_dir / f"{name}.so"
    if extension_path.exists():
        logger.warning(
            "Removing torch extension lock for %s at %s because compiled extension %s already exists",
            name,
            lock_path,
            extension_path,
        )
        lock_path.unlink(missing_ok=True)
        return

    try:
        lock_age_sec = time.time() - lock_path.stat().st_mtime
    except FileNotFoundError:
        return

    if lock_age_sec <= _STALE_LOCK_MAX_AGE_SEC:
        return

    logger.warning(
        "Removing old torch extension lock for %s at %s (age %.1fs)",
        name,
        lock_path,
        lock_age_sec,
    )
    lock_path.unlink(missing_ok=True)


def safe_load_extension(
    *,
    name: str,
    sources: list[str],
    extra_cflags: list[str] | None = None,
    extra_cuda_cflags: list[str] | None = None,
    extra_include_paths: list[str] | None = None,
    verbose: bool = False,
) -> Any:
    with _host_build_lock(name):
        _maybe_clear_stale_lock(name)
        return load(
            name=name,
            sources=sources,
            extra_cflags=extra_cflags,
            extra_cuda_cflags=extra_cuda_cflags,
            extra_include_paths=extra_include_paths,
            build_directory=None,
            verbose=verbose,
        )


__all__ = ["safe_load_extension"]
