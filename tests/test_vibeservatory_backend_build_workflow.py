from metta.common.util.fs import get_repo_root


def test_backend_image_installs_openal_for_mettagrid_bindings() -> None:
    repo_root = get_repo_root()
    dockerfile = (repo_root / "devops/docker/Dockerfile.backend").read_text()
    workflow = (repo_root / ".github/workflows/deploy-vibeservatory.yml").read_text()

    assert "libopenal-dev" in dockerfile
    assert '"trainboard/**"' in workflow
