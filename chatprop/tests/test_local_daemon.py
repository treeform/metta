from pathlib import Path

from metta.chatprop.local.daemon import get_status


def test_status_handles_empty_archive(tmp_path: Path, make_chatprop_config) -> None:
    config = make_chatprop_config(tmp_path)
    status = get_status(config)
    assert status.transcript_count == 0
    assert status.metadata_count == 0
    assert status.indexed_branch_count == 0
    assert status.manifest_entry_count == 0
