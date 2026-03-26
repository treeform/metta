from __future__ import annotations

import os
import time
from pathlib import Path

from cortex.kernels.cuda import extension_loader


def test_extension_loader_clears_recent_lock_when_extension_exists(monkeypatch, tmp_path: Path) -> None:
    build_dir = tmp_path / "agalite_discounted_sum"
    build_dir.mkdir()
    lock_path = build_dir / "lock"
    lock_path.write_text("")
    (build_dir / "agalite_discounted_sum.so").write_text("")

    monkeypatch.setattr(extension_loader, "_get_build_directory", lambda name, verbose=False: str(build_dir))

    extension_loader._maybe_clear_stale_lock("agalite_discounted_sum")

    assert not lock_path.exists()


def test_extension_loader_clears_old_lock_when_extension_exists(monkeypatch, tmp_path: Path) -> None:
    build_dir = tmp_path / "agalite_discounted_sum"
    build_dir.mkdir()
    lock_path = build_dir / "lock"
    lock_path.write_text("")
    (build_dir / "agalite_discounted_sum.so").write_text("")
    old_time = time.time() - extension_loader._STALE_LOCK_MAX_AGE_SEC - 1
    os.utime(lock_path, (old_time, old_time))

    monkeypatch.setattr(extension_loader, "_get_build_directory", lambda name, verbose=False: str(build_dir))

    extension_loader._maybe_clear_stale_lock("agalite_discounted_sum")

    assert not lock_path.exists()
