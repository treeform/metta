from pathlib import Path
from unittest.mock import MagicMock, patch

from softmax.wt.worktree import list_worktrees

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
    with patch("softmax.wt.worktree.subprocess.run", return_value=mock_result):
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
    with patch("softmax.wt.worktree.subprocess.run", return_value=mock_result):
        wts = list_worktrees()

    assert len(wts) == 1
    assert wts[0].branch == "main"
