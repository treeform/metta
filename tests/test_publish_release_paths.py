from metta.common.util.fs import get_repo_root
from metta.setup.tools import publish
from metta.setup.tools.publish import Package, _package_dir_for_package


def test_softmax_publish_uses_softmax_cli_package_dir() -> None:
    assert _package_dir_for_package(Package.SOFTMAX) == "softmax-cli"


def test_release_softmax_workflow_builds_softmax_cli_package() -> None:
    repo_root = get_repo_root()
    release_workflow = (repo_root / ".github/workflows/release-softmax.yml").read_text()

    assert "python -m build --outdir dist packages/softmax-cli" in release_workflow


def test_pin_dependency_versions_skips_noop_pins(tmp_path, monkeypatch) -> None:
    pyproject_path = tmp_path / "packages" / "cogames" / "pyproject.toml"
    pyproject_path.parent.mkdir(parents=True)
    pyproject_path.write_text('dependencies = ["mettagrid==0.25.3", "softmax-cli>=0.1.0"]\n')

    monkeypatch.setattr(publish, "get_repo_root", lambda: str(tmp_path))

    publish._pin_dependency_versions(package="cogames", pins={"mettagrid": "0.25.3"}, dry_run=True)

    assert pyproject_path.read_text() == 'dependencies = ["mettagrid==0.25.3", "softmax-cli>=0.1.0"]\n'
