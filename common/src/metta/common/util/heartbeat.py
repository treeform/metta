import os
from pathlib import Path


def record_heartbeat() -> None:
    """Record a heartbeat by updating the file's modification time."""
    heartbeat_file_path = os.environ.get("HEARTBEAT_FILE")
    if not heartbeat_file_path:
        return  # No heartbeat file configured

    Path(heartbeat_file_path).parent.mkdir(parents=True, exist_ok=True)
    Path(heartbeat_file_path).touch()
