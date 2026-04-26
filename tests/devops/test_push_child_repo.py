import importlib.util
import os
from pathlib import Path

PUSH_CHILD_REPO_PATH = Path(__file__).resolve().parents[2] / "devops" / "git" / "push_child_repo.py"
SPEC = importlib.util.spec_from_file_location("push_child_repo", PUSH_CHILD_REPO_PATH)
assert SPEC is not None
assert SPEC.loader is not None
push_child_repo = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(push_child_repo)


def test_copy_source_lfs_objects_skips_same_file(tmp_path, monkeypatch):
    source_path = tmp_path / "source"
    filtered_path = tmp_path / "filtered"
    source_lfs = source_path / ".git" / "lfs" / "objects"
    source_object = source_lfs / "aa" / "bb" / "aabb"
    filtered_object = filtered_path / ".git" / "lfs" / "objects" / "aa" / "bb" / "aabb"
    source_object.parent.mkdir(parents=True)
    filtered_object.parent.mkdir(parents=True)
    source_object.write_text("blob")
    os.link(source_object, filtered_object)

    monkeypatch.setattr(push_child_repo.git, "run_git_in_dir", lambda *_args: ".git")

    push_child_repo.copy_source_lfs_objects(source_path, filtered_path)

    assert filtered_object.read_text() == "blob"


def test_copy_source_lfs_objects_copies_missing_file(tmp_path, monkeypatch):
    source_path = tmp_path / "source"
    filtered_path = tmp_path / "filtered"
    source_lfs = source_path / ".git" / "lfs" / "objects"
    source_object = source_lfs / "aa" / "bb" / "aabb"
    filtered_object = filtered_path / ".git" / "lfs" / "objects" / "aa" / "bb" / "aabb"
    source_object.parent.mkdir(parents=True)
    source_object.write_text("blob")

    monkeypatch.setattr(push_child_repo.git, "run_git_in_dir", lambda *_args: ".git")

    push_child_repo.copy_source_lfs_objects(source_path, filtered_path)

    assert filtered_object.read_text() == "blob"


def test_retarget_tags_moves_tags_from_pre_transform_commit(tmp_path, monkeypatch):
    calls = []

    def fake_run_git_in_dir(path: Path, *args: str) -> str:
        calls.append((path, args))
        if args == ("tag", "--points-at", "old-head"):
            return "cogames-v0.26.4\n"
        return ""

    monkeypatch.setattr(push_child_repo.git, "run_git_in_dir", fake_run_git_in_dir)

    push_child_repo.retarget_tags(tmp_path, old_ref="old-head", new_ref="new-head")

    assert calls == [
        (tmp_path, ("tag", "--points-at", "old-head")),
        (tmp_path, ("tag", "--force", "cogames-v0.26.4", "new-head")),
    ]
