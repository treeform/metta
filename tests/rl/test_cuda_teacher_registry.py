from __future__ import annotations

import pytest

from cogames.games.cogs_vs_clips.missions.machina_1 import MACHINA_1_MAP_BUILDER
from metta.rl.training.cuda_teacher import _CUDA_TEACHER_REGISTRY, _discover_cuda_teachers
from metta.rl.training.cuda_teacher.cuda_dinky_policy import (
    DEFAULT_CINKY_MAP_H,
    DEFAULT_CINKY_MAP_W,
    _resolve_cinky_map_size,
    _validate_cinky_map_size,
)
from mettagrid.policy.loader import resolve_policy_class_path


def test_cuda_dinky_uses_cinky_alias_and_leaves_dinky_unclaimed() -> None:
    _discover_cuda_teachers()

    cuda_dinky_policy = _CUDA_TEACHER_REGISTRY.get("cinky")
    assert cuda_dinky_policy is not None
    assert cuda_dinky_policy.__name__ == "CudaDinkyPolicy"
    assert "dinky" not in _CUDA_TEACHER_REGISTRY

    assert resolve_policy_class_path("cinky").endswith("CudaDinkyPolicy")
    assert not resolve_policy_class_path("dinky").endswith("CudaDinkyPolicy")


def test_cinky_defaults_to_machina1_playable_map_size() -> None:
    assert MACHINA_1_MAP_BUILDER.width is not None
    assert MACHINA_1_MAP_BUILDER.height is not None
    expected = (
        MACHINA_1_MAP_BUILDER.width + 2 * MACHINA_1_MAP_BUILDER.border_width,
        MACHINA_1_MAP_BUILDER.height + 2 * MACHINA_1_MAP_BUILDER.border_width,
    )
    assert (DEFAULT_CINKY_MAP_W, DEFAULT_CINKY_MAP_H) == expected
    assert _resolve_cinky_map_size("metta://policy/cinky") == expected


def test_cinky_allows_map_size_override_via_uri() -> None:
    assert _resolve_cinky_map_size("metta://policy/cinky?map_w=96&map_h=72") == (96, 72)


def test_cinky_allows_map_size_at_uint8_coord_limit() -> None:
    assert _validate_cinky_map_size(256, 98) == (256, 98)


def test_cinky_rejects_map_size_over_uint8_coord_range() -> None:
    with pytest.raises(ValueError, match="256"):
        _validate_cinky_map_size(257, 98)
