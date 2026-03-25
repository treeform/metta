from __future__ import annotations

from metta.rl.training.cuda_teacher import _CUDA_TEACHER_REGISTRY, _discover_cuda_teachers
from mettagrid.policy.loader import resolve_policy_class_path


def test_cuda_dinky_uses_cinky_alias_and_leaves_dinky_unclaimed() -> None:
    _discover_cuda_teachers()

    cuda_dinky_policy = _CUDA_TEACHER_REGISTRY.get("cinky")
    assert cuda_dinky_policy is not None
    assert cuda_dinky_policy.__name__ == "CudaDinkyPolicy"
    assert "dinky" not in _CUDA_TEACHER_REGISTRY

    assert resolve_policy_class_path("cinky").endswith("CudaDinkyPolicy")
    assert not resolve_policy_class_path("dinky").endswith("CudaDinkyPolicy")
