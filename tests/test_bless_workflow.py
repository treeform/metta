from metta.common.util.fs import get_repo_root


def test_bless_workflow_only_allows_human_authors_to_self_bless() -> None:
    workflow = (get_repo_root() / ".github/workflows/bless.yml").read_text()

    assert 'LABELER_TYPE="${{ github.event.sender.type }}"' in workflow
    assert 'PR_AUTHOR_TYPE="${{ github.event.pull_request.user.type }}"' in workflow
    assert "is not a human user, removing label" in workflow
    assert '[[ "$LABELER" == *"[bot]"* ]]' in workflow
    assert '[[ "$PR_AUTHOR" == *"[bot]"* ]]' in workflow


def test_agent_configs_block_bless_label_mutations() -> None:
    repo_root = get_repo_root()
    claude_settings = (repo_root / ".claude/settings.json").read_text()
    codex_settings = (repo_root / ".codex/settings.local.json").read_text()

    for settings in (claude_settings, codex_settings):
        assert "Bash(gh pr edit:*--add-label*blessed*)" in settings
        assert "Bash(gh label create:*blessed*)" in settings
        assert "Bash(gh api:*issues/*/labels*blessed*)" in settings
        assert "Bash(gh api graphql:*addLabelsToLabelable*)" in settings


def test_pr_bless_skill_requires_manual_human_labeling() -> None:
    skill = (get_repo_root() / "skills/pr.bless/SKILL.md").read_text()

    assert "Automated agents must not apply the `blessed` label themselves." in skill
    assert "Tell the human PR author to add the `blessed` label manually in GitHub" in skill
    assert 'gh pr edit "$PR_NUM" --add-label "blessed"' not in skill
