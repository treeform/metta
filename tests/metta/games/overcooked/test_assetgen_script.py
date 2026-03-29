from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
ASSETGEN_SCRIPT = REPO_ROOT / "scripts" / "assetgen" / "generate_assets.py"
ASSET_PROMPT_ROWS = REPO_ROOT / "scripts" / "assetgen" / "asset_prompt_rows.py"


def _load_assetgen_module():
    spec = importlib.util.spec_from_file_location("test_generate_assets", ASSETGEN_SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    old_path = list(sys.path)
    try:
        sys.path.insert(0, str(ASSETGEN_SCRIPT.parent))
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = old_path
    return module


def _load_asset_prompt_rows_module():
    spec = importlib.util.spec_from_file_location("test_asset_prompt_rows", ASSET_PROMPT_ROWS)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("extra_args", [["--dry-run"], ["--postprocess-only", "--dry-run"]])
def test_assetgen_local_only_modes_do_not_load_genai_sdk(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    extra_args: list[str],
) -> None:
    module = _load_assetgen_module()
    prompts = tmp_path / "assets.tsv"
    prompts.write_text("sample.png\tA tiny test sprite\n", encoding="utf-8")

    def fail_if_called():
        raise AssertionError("GenAI SDK should not load in local-only modes")

    monkeypatch.setattr(module, "_load_genai_sdk", fail_if_called)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "generate_assets.py",
            "--prompts",
            str(prompts),
            "--out-dir",
            str(tmp_path / "out"),
            *extra_args,
        ],
    )

    module.main()

    assert "sample.png" in capsys.readouterr().out


def test_iter_oriented_rows_keeps_flip_source_when_only_targets_derived_orientation(tmp_path: Path) -> None:
    module = _load_asset_prompt_rows_module()
    prompts = tmp_path / "assets.tsv"
    prompts.write_text("sprites/unit.{dir}.png\tA {orientation}\torient=unit\n", encoding="utf-8")

    rows = module.load_oriented_rows(prompts)
    outputs = list(module.iter_oriented_rows(rows, "s", {"unit.e.png"}))

    assert {output.filename for output in outputs} == {"sprites/unit.e.png", "sprites/unit.w.png"}
