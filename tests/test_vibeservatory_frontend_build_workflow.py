from metta.common.util.fs import get_repo_root


def test_vibeservatory_frontend_image_build_passes_profile_api_base_url() -> None:
    repo_root = get_repo_root()
    dockerfile = (repo_root / "devops/docker/Dockerfile.vibeservatory-frontend").read_text()
    workflow = (repo_root / ".github/workflows/build-vibeservatory-image.yml").read_text()

    assert "ARG NEXT_PUBLIC_PROFILE_API_BASE_URL" in dockerfile
    assert "NEXT_PUBLIC_PROFILE_API_BASE_URL=https://api.vibeservatory.softmax-research.net" in workflow
    assert "DASHBOARD_NEXT_PUBLIC_PROFILE_API_BASE_URL" not in dockerfile
    assert "PROFILE_API_PROXY_URL" not in dockerfile
    assert "DASHBOARD_NEXT_PUBLIC_PROFILE_API_BASE_URL" not in workflow
    assert "PROFILE_API_PROXY_URL" not in workflow
    assert "NEXT_PUBLIC_DASHBOARD_API_BASE_URL" not in workflow
