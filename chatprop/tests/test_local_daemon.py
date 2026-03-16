import json
from pathlib import Path

from metta.chatprop.local.daemon import get_status, upload_session


def test_status_handles_empty_archive(tmp_path: Path, make_chatprop_config) -> None:
    config = make_chatprop_config(tmp_path)
    status = get_status(config)
    assert status.transcript_count == 0
    assert status.metadata_count == 0
    assert status.indexed_branch_count == 0
    assert status.manifest_entry_count == 0


def test_upload_session_skips_invalid_rows_and_uses_session_meta_id(tmp_path: Path, make_chatprop_config) -> None:
    config = make_chatprop_config(tmp_path)
    transcript_dir = config.codex.path.expanduser()
    transcript_dir.mkdir(parents=True)
    transcript = tmp_path / "session.jsonl"
    transcript.write_text(
        "\n".join(
            [
                "not json",
                json.dumps({"timestamp": "2026-03-01T12:00:00Z", "type": "user"}),
                json.dumps(
                    {
                        "type": "session_meta",
                        "payload": {"id": "session-from-meta"},
                    }
                ),
                json.dumps({"timestamp": "2026-03-01T12:05:00Z", "type": "assistant"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    transcript.rename(transcript_dir / transcript.name)
    metadata = upload_session(config, "session")

    assert metadata.session_id == "session-from-meta"
    assert metadata.source == "codex"
    assert metadata.started_at == "2026-03-01T12:00:00Z"
    assert metadata.ended_at == "2026-03-01T12:05:00Z"
    assert (config.state_dir / "manifest.json").is_file()
    assert (config.state_dir / "archive" / "index.json").is_file()
    assert (config.state_dir / "archive" / "metadata" / "session-from-meta.json").is_file()
