from pathlib import Path
from unittest.mock import MagicMock, patch

from softmaxwt.worktree import git_root, list_worktrees

PORCELAIN_OUTPUT = """\
worktree /home/user/repo
HEAD abc1234567890
branch refs/heads/main

worktree /home/user/repo/.worktrees/foo
HEAD def4567890123
branch refs/heads/wt/foo

"""


def test_list_worktrees_parses_porcelain():
    mock_result = MagicMock(stdout=PORCELAIN_OUTPUT)
    with patch("softmaxwt.worktree.subprocess.run", return_value=mock_result):
        wts = list_worktrees()

    assert len(wts) == 2
    assert wts[0].path == Path("/home/user/repo")
    assert wts[0].branch == "main"
    assert wts[0].head == "abc1234567890"
    assert wts[1].path == Path("/home/user/repo/.worktrees/foo")
    assert wts[1].branch == "wt/foo"


PORCELAIN_NO_TRAILING_NEWLINE = """\
worktree /repo
HEAD aaa
branch refs/heads/main"""


def test_list_worktrees_no_trailing_blank_line():
    mock_result = MagicMock(stdout=PORCELAIN_NO_TRAILING_NEWLINE)
    with patch("softmaxwt.worktree.subprocess.run", return_value=mock_result):
        wts = list_worktrees()

    assert len(wts) == 1
    assert wts[0].branch == "main"


def test_git_root_returns_parent_of_common_dir():
    mock_result = MagicMock(stdout="/home/user/repo/.git\n")
    with patch("softmaxwt.worktree.subprocess.run", return_value=mock_result) as mock_run:
        root = git_root()

    assert root == Path("/home/user/repo")
    mock_run.assert_called_once_with(
        ["git", "rev-parse", "--git-common-dir"],
        capture_output=True,
        text=True,
    )


def test_git_root_works_from_worktree():
    """--git-common-dir returns the main .git even from a linked worktree."""
    mock_result = MagicMock(stdout="/home/user/repo/.git\n")
    with patch("softmaxwt.worktree.subprocess.run", return_value=mock_result):
        root = git_root()

    # Should be the main repo root, not the worktree path.
    assert root == Path("/home/user/repo")
