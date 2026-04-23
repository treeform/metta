from unittest.mock import patch

from metta.app_backend.episode_runner_images import (
    build_episode_runner_compat_image,
    get_episode_runner_image_for_compat,
)


def test_get_episode_runner_image_for_current_compat_returns_none() -> None:
    with patch("metta.app_backend.episode_runner_images.get_compat_version", return_value="0.26"):
        assert get_episode_runner_image_for_compat("0.26") is None


def test_get_episode_runner_image_for_older_compat_returns_tagged_image() -> None:
    with patch("metta.app_backend.episode_runner_images.get_compat_version", return_value="0.26"):
        assert get_episode_runner_image_for_compat("0.25") == build_episode_runner_compat_image("0.25")
