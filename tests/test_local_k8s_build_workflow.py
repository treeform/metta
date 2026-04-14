from metta.common.util.fs import get_repo_root


def test_local_k8s_episode_runner_image_installs_openal_for_mettascope_bindings() -> None:
    repo_root = get_repo_root()
    dockerfile = (repo_root / "metta/setup/tools/dev/Dockerfile.episode_runner.local").read_text()

    assert "libopenal-dev" in dockerfile
