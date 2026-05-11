from metta.common.util.fs import get_repo_root


def test_backend_image_installs_openal_for_mettagrid_bindings() -> None:
    repo_root = get_repo_root()
    dockerfile = (repo_root / "devops/docker/Dockerfile.backend").read_text()
    workflow = (repo_root / ".github/workflows/deploy-vibeservatory.yml").read_text()

    assert "libopenal-dev" in dockerfile
    assert '"trainboard/**"' in workflow


def test_vibeservatory_backend_secret_includes_observatory_auth_secret() -> None:
    repo_root = get_repo_root()
    secrets_tf = (repo_root / "devops/tf/observatory/secrets.tf").read_text()
    vibeservatory_secret = secrets_tf.split('resource "kubernetes_secret" "vibeservatory_env"', maxsplit=1)[1]

    assert "OBSERVATORY_AUTH_SECRET = random_password.auth_secret.result" in vibeservatory_secret
