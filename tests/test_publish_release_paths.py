import pytest

from metta.common.util.fs import get_repo_root
from metta.setup.tools import publish
from metta.setup.tools.publish import Package, _package_dir_for_package


def test_softmax_publish_uses_softmax_cli_package_dir() -> None:
    assert _package_dir_for_package(Package.SOFTMAX) == "softmax-cli"


def test_release_softmax_workflow_builds_softmax_cli_package() -> None:
    repo_root = get_repo_root()
    release_workflow = (repo_root / ".github/workflows/release-softmax.yml").read_text()

    assert "python -m build --outdir dist packages/softmax-cli" in release_workflow


def test_release_softmax_smoke_is_not_coupled_to_cogames_release() -> None:
    repo_root = get_repo_root()
    release_workflow = (repo_root / ".github/workflows/release-softmax.yml").read_text()
    test_job = release_workflow.split("  test:", 1)[1].split("  publish:", 1)[0]

    assert "pip install packages/softmax-cli" in test_job
    assert "packages/cogames" not in test_job
    assert "softmax cogames --help" not in test_job


def test_release_cogames_smoke_installs_cogsguard_extra_with_tests() -> None:
    repo_root = get_repo_root()
    release_workflow = (repo_root / ".github/workflows/release-cogames.yml").read_text()
    install_step = release_workflow.split("- name: Install cogames with test dependencies", 1)[1].split(
        "- name: Run tests",
        1,
    )[0]
    test_step = release_workflow.split("- name: Run tests", 1)[1].split(
        "  publish:",
        1,
    )[0]

    assert 'uv pip install --system ".[test,cogsguard]"' in install_step
    assert "python -m pytest tests/ -v --ignore=tests/docsync" in test_step
    assert "standalone_game" not in release_workflow


def test_pin_dependency_versions_skips_noop_pins(tmp_path, monkeypatch) -> None:
    pyproject_path = tmp_path / "packages" / "cogames" / "pyproject.toml"
    pyproject_path.parent.mkdir(parents=True)
    pyproject_path.write_text('dependencies = ["mettagrid==0.25.3", "softmax-cli>=0.1.0"]\n')

    monkeypatch.setattr(publish, "get_repo_root", lambda: str(tmp_path))

    publish._pin_dependency_versions(package="cogames", pins={"mettagrid": "0.25.3"}, dry_run=True)

    assert pyproject_path.read_text() == 'dependencies = ["mettagrid==0.25.3", "softmax-cli>=0.1.0"]\n'


def test_cogames_publish_pins_before_dependency_tags_and_syncs_child_before_parent_tag(monkeypatch) -> None:
    events: list[tuple[str, str, object]] = []
    versions = {
        Package.COGAMES: "0.26.3",
        Package.METTAGRID: "0.26.6",
        Package.SOFTMAX: "0.26.3",
    }

    monkeypatch.setattr(publish, "_is_working_tree_clean", lambda: True)
    monkeypatch.setattr(publish, "_is_on_main_branch", lambda: True)
    monkeypatch.setattr(publish.gitta, "run_git", lambda *args: "")
    monkeypatch.setattr(publish.gitta, "get_current_branch", lambda: "main")
    monkeypatch.setattr(publish.gitta, "get_current_commit", lambda: "abc123")
    monkeypatch.setattr(publish, "_get_latest_version_for_package", lambda package: "0.26.2")
    monkeypatch.setattr(
        publish,
        "_get_next_version",
        lambda *, package, version_override: version_override or versions[Package(package)],
    )
    monkeypatch.setattr(publish.typer, "confirm", lambda *args, **kwargs: True)
    monkeypatch.setattr(
        publish,
        "_pin_dependency_versions",
        lambda *, package, pins, dry_run: events.append(("pin", package, pins.copy())) or "pin-branch",
    )
    monkeypatch.setattr(
        publish,
        "_submit_pin_branch_for_auto_merge",
        lambda *, branch_name, dry_run: events.append(("submit-pin-pr", branch_name, dry_run)),
    )

    def create_tag(*, package: str, version: str, dry_run: bool) -> str:
        events.append(("create-tag", str(package), version))
        return publish._tag_name_for_package(package=str(package), version=version)

    monkeypatch.setattr(publish, "_create_tag_in_monorepo", create_tag)
    monkeypatch.setattr(
        publish,
        "_push_tag_to_monorepo",
        lambda *, tag, remote, dry_run: events.append(("push-tag", tag, remote)),
    )
    monkeypatch.setattr(
        publish,
        "_push_git_history_to_child_repo",
        lambda *, package, dry_run: events.append(("child", package, dry_run)),
    )
    monkeypatch.setattr(publish, "_post_to_discord", lambda *args, **kwargs: None)

    version = publish._publish(
        package=Package.COGAMES,
        version_override=None,
        remote="origin",
        push_git_history_to_child_repo=True,
        create_and_push_tag_to_monorepo=True,
        mettagrid_version_to_pin=None,
        softmax_version_to_pin=None,
        dry_run=False,
        skip_git_checks=False,
    )

    assert version == "0.26.3"
    assert events == [
        ("pin", "cogames", {"mettagrid": "0.26.6", "softmax-cli": "0.26.3"}),
        ("create-tag", "mettagrid", "0.26.6"),
        ("push-tag", "mettagrid-v0.26.6", "origin"),
        ("child", "mettagrid", False),
        ("create-tag", "softmax", "0.26.3"),
        ("push-tag", "softmax-v0.26.3", "origin"),
        ("child", "softmax-cli", False),
        ("submit-pin-pr", "pin-branch", False),
        ("create-tag", "cogames", "0.26.3"),
        ("child", "cogames", False),
        ("push-tag", "cogames-v0.26.3", "origin"),
    ]


def test_cogames_publish_does_not_submit_pin_pr_when_dependency_publish_fails(monkeypatch) -> None:
    events: list[tuple[str, str, object]] = []
    versions = {
        Package.COGAMES: "0.26.3",
        Package.METTAGRID: "0.26.6",
        Package.SOFTMAX: "0.26.3",
    }

    monkeypatch.setattr(publish, "_is_working_tree_clean", lambda: True)
    monkeypatch.setattr(publish, "_is_on_main_branch", lambda: True)
    monkeypatch.setattr(publish.gitta, "run_git", lambda *args: "")
    monkeypatch.setattr(publish.gitta, "get_current_branch", lambda: "main")
    monkeypatch.setattr(publish.gitta, "get_current_commit", lambda: "abc123")
    monkeypatch.setattr(publish, "_get_latest_version_for_package", lambda package: "0.26.2")
    monkeypatch.setattr(
        publish,
        "_get_next_version",
        lambda *, package, version_override: version_override or versions[Package(package)],
    )
    monkeypatch.setattr(publish.typer, "confirm", lambda *args, **kwargs: True)
    monkeypatch.setattr(
        publish,
        "_pin_dependency_versions",
        lambda *, package, pins, dry_run: events.append(("pin", package, pins.copy())) or "pin-branch",
    )
    monkeypatch.setattr(
        publish,
        "_submit_pin_branch_for_auto_merge",
        lambda *, branch_name, dry_run: events.append(("submit-pin-pr", branch_name, dry_run)),
    )

    def create_tag(*, package: str, version: str, dry_run: bool) -> str:
        events.append(("create-tag", str(package), version))
        if package == Package.METTAGRID:
            raise RuntimeError("mettagrid publish failed")
        return publish._tag_name_for_package(package=str(package), version=version)

    monkeypatch.setattr(publish, "_create_tag_in_monorepo", create_tag)

    with pytest.raises(RuntimeError, match="mettagrid publish failed"):
        publish._publish(
            package=Package.COGAMES,
            version_override=None,
            remote="origin",
            push_git_history_to_child_repo=True,
            create_and_push_tag_to_monorepo=True,
            mettagrid_version_to_pin=None,
            softmax_version_to_pin=None,
            dry_run=False,
            skip_git_checks=False,
        )

    assert events == [
        ("pin", "cogames", {"mettagrid": "0.26.6", "softmax-cli": "0.26.3"}),
        ("create-tag", "mettagrid", "0.26.6"),
    ]
