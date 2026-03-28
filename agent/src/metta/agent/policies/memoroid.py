from __future__ import annotations

from typing import Optional

from cortex.cells import AxonCellConfig, CellConfig, mLSTMCellConfig, sLSTMCellConfig
from cortex.config import mLSTMCoreConfig, sLSTMCoreConfig
from pydantic import Field

from metta.agent.policies.default import DefaultPolicyConfig


def _default_memoroid_cells() -> list[CellConfig]:
    return [
        AxonCellConfig(),
        mLSTMCellConfig(core=mLSTMCoreConfig(num_heads=4, chunk_size=256, conv1d_kernel_size=4)),
        sLSTMCellConfig(core=sLSTMCoreConfig(num_heads=4, conv1d_kernel_size=4)),
    ]


class MemoroidPolicyConfig(DefaultPolicyConfig):
    """DefaultPolicy variant with a memoroid-centric recurrent stack."""

    pass_state_during_training: bool = True
    cortex_num_layers: int = 1
    cortex_cells: Optional[list[CellConfig]] = Field(default_factory=_default_memoroid_cells)


__all__ = ["MemoroidPolicyConfig"]
