from pathlib import Path

from metta.setup.tools.codebase import FOLDER_DIAGRAM_PATH, MARKER_END, MARKER_START, _generate_mermaid, _parse_folders

REPO_ROOT = Path(__file__).parent.parent
DOC_PATH = REPO_ROOT / FOLDER_DIAGRAM_PATH


def test_folder_diagram_is_up_to_date():
    """Verify the docs/folder-hierarchy.md diagram matches .importlinter.

    If this test fails, run: metta codebase generate-folder-diagram
    """
    folders = _parse_folders()
    expected_mermaid = _generate_mermaid(folders)

    doc_content = DOC_PATH.read_text()
    start_idx = doc_content.find(MARKER_START)
    end_idx = doc_content.find(MARKER_END)

    assert start_idx != -1, f"Marker '{MARKER_START}' not found in {FOLDER_DIAGRAM_PATH}"
    assert end_idx != -1, f"Marker '{MARKER_END}' not found in {FOLDER_DIAGRAM_PATH}"

    actual_content = doc_content[start_idx + len(MARKER_START) : end_idx].strip()

    assert actual_content == expected_mermaid.strip(), (
        f"{FOLDER_DIAGRAM_PATH} is out of date with .importlinter.\nRun: metta codebase generate-folder-diagram"
    )
