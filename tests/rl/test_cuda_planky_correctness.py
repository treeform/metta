"""Correctness test: compare CUDA planky teacher actions against Nim reference.

Runs episodes on multiple map types and agent counts, feeding identical
observations to both the Nim planky agent and the CUDA planky kernel.
Reports per-step agreement rate.

Requires a CUDA GPU to run (the CUDA extension is JIT-compiled on first use).

Divergence sources (all produce move-direction disagreements, never goal/action-type):
- A* tie-breaking: Nim uses lazy deletion (duplicate heap entries, skip on pop),
  CUDA uses mark-on-expand (prevent duplicate pushes). Both find optimal-cost paths
  but pick different routes when multiple equal-cost paths exist.
- Exploration RNG: Both use xoroshiro128+ but call sequences diverge after first
  A* difference, producing different random directions.
- Gameplay cascading: With step_with="nim", CUDA's internal state (position, map)
  diverges from the env (driven by Nim actions), making later comparisons meaningless.
  ~50% agreement is expected (near-random for 4 directions).
"""

import importlib.util
from pathlib import Path

import pytest
import torch
from cortex.kernels.cuda.extension_loader import safe_load_extension

from mettagrid.policy.policy import PolicySpec
from tests.rl.cuda_teacher_harness import run_comparison


def _has_external_cogames_agents_policy() -> bool:
    spec = importlib.util.find_spec("cogames_agents")
    if spec is None or spec.origin is None:
        return False
    if Path(spec.origin).resolve() == Path.cwd().resolve() / "cogames_agents" / "__init__.py":
        return False
    return importlib.util.find_spec("cogames_agents.policy") is not None


# Skip entire module when CUDA or the optional external policy package is unavailable.
pytestmark = [
    pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available"),
    pytest.mark.skipif(
        not _has_external_cogames_agents_policy(),
        reason="cogames_agents is an optional external policy package",
    ),
]

_SUPERVISOR_SPEC = PolicySpec(class_path="cogames_agents.policy.nim_agents.agents.NlankyAgentsMultiPolicy")

if torch.cuda.is_available():
    from metta.rl.training.cuda_teacher.cuda_planky_policy import CUDA_DIR, _sources_hash

    _PLANKY_EXT = safe_load_extension(
        name=f"planky_cuda_{_sources_hash()}",
        sources=[str(CUDA_DIR / "planky_cuda.cu")],
        extra_include_paths=[str(CUDA_DIR)],
        extra_cuda_cflags=["-O3", "--use_fast_math"],
        verbose=False,
    )
else:
    _PLANKY_EXT = None


def _cuda_planky_factory(policy_env_info, device):
    from metta.rl.training.cuda_teacher.cuda_planky_policy import CudaPlankyPolicy  # noqa: PLC0415

    return CudaPlankyPolicy(policy_env_info, device)


def test_cuda_planky_accepts_cogsguard_scale_role_tables():
    roles_tensor = torch.zeros(4096, dtype=torch.int8)
    _PLANKY_EXT.set_roles(roles_tensor, -1)


@pytest.mark.timeout(300)
def test_cuda_planky_targets_visible():
    """When targets are immediately visible, CUDA and Nim should agree well."""
    pct, _, _ = run_comparison(
        "evals.diagnostic_chest_navigation1",
        cogs=2,
        num_steps=50,
        supervisor_spec=_SUPERVISOR_SPEC,
        cuda_teacher_factory=_cuda_planky_factory,
    )
    assert pct > 90.0, f"Agreement too low on diagnostic map: {pct:.1f}%"


def test_cuda_planky_machina1_dense():
    """On machina1 with noop stepping, goal logic should match perfectly.

    Divergence ~step 80+ comes from A* tie-breaking on exploration paths.
    """
    pct, _, _ = run_comparison(
        "machina_1",
        cogs=8,
        num_steps=200,
        supervisor_spec=_SUPERVISOR_SPEC,
        cuda_teacher_factory=_cuda_planky_factory,
    )
    assert pct > 70.0, f"Agreement too low on machina1 8-cog: {pct:.1f}%"


def test_cuda_planky_machina1_sparse():
    """On machina1 with fewer agents, exploration RNG causes some divergence.

    Planky's stateful behavior (role switching, blackboard, goal hysteresis)
    means a single early mismatch can cascade. We accept lower agreement but
    still expect reasonable overlap.
    """
    pct, _, _ = run_comparison(
        "machina_1",
        cogs=4,
        num_steps=200,
        supervisor_spec=_SUPERVISOR_SPEC,
        cuda_teacher_factory=_cuda_planky_factory,
    )
    assert pct > 40.0, f"Agreement too low on machina1 4-cog: {pct:.1f}%"


def test_cuda_planky_gameplay_dense():
    """With actual gameplay, cascading divergence starts at step 2.

    Env is stepped with Nim actions, so CUDA's internal state diverges immediately.
    ~50% agreement is expected (near-random for 4 move directions). This test
    verifies no catastrophic bugs (crash, all-noop, etc.), not exact parity.
    """
    pct, _, _ = run_comparison(
        "machina_1",
        cogs=8,
        num_steps=200,
        supervisor_spec=_SUPERVISOR_SPEC,
        cuda_teacher_factory=_cuda_planky_factory,
        step_with="nim",
    )
    assert pct > 40.0, f"Gameplay agreement too low on machina1 8-cog: {pct:.1f}%"


def test_cuda_planky_gameplay_long():
    """Long gameplay past scrambler conversion at step 1000.

    Same cascading divergence as gameplay_dense but over longer horizon.
    Verifies no crashes or state corruption over extended play.
    """
    pct, _, _ = run_comparison(
        "machina_1",
        cogs=8,
        num_steps=1200,
        supervisor_spec=_SUPERVISOR_SPEC,
        cuda_teacher_factory=_cuda_planky_factory,
        step_with="nim",
    )
    assert pct > 35.0, f"Long gameplay agreement too low: {pct:.1f}%"
