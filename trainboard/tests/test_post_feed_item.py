from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _load_post_feed_item_module():
    module_path = Path(__file__).resolve().parents[1] / "post-feed-item.py"
    spec = importlib.util.spec_from_file_location("trainboard_post_feed_item", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_post_feed_item_rejects_noncanonical_run_kind() -> None:
    module = _load_post_feed_item_module()

    assert "training_run" in module.FEED_POST_KIND_CHOICES
    assert "run" not in module.FEED_POST_KIND_CHOICES
    with pytest.raises(SystemExit):
        module.parse_args(
            [
                "--kind",
                "run",
                "--header",
                "Training run",
                "--body",
                "Run completed.",
            ]
        )
