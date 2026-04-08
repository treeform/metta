from __future__ import annotations

import mimetypes
from collections.abc import Callable
from pathlib import Path

from fastapi import HTTPException


def load_frontend_asset(
    *,
    frontend_root: Path,
    resolve_target: Callable[[Path, str], Path | None],
    base_path: str,
    base_path_placeholder: str,
    file_name: str,
    is_static: bool,
) -> tuple[bytes, str]:
    base = frontend_root / ("static" if is_static else "templates")
    target = resolve_target(base, file_name)
    if target is None or not target.is_file():
        raise HTTPException(status_code=404, detail="Missing file")

    mime_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
    body = target.read_bytes()
    if not is_static and file_name == "index.html":
        body = body.decode("utf-8").replace(base_path_placeholder, base_path).encode("utf-8")
        mime_type = "text/html; charset=utf-8"
    return body, mime_type
