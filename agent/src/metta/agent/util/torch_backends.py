from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Optional

from torch.nn.attention import SDPBackend, sdpa_kernel


def build_sdpa_context(
    *,
    prefer_flash: bool = True,
    prefer_mem_efficient: bool = True,
    prefer_math: bool = True,
    set_priority: bool = True,
) -> Optional[AbstractContextManager]:
    backends = []
    if prefer_flash:
        backends.append(SDPBackend.FLASH_ATTENTION)
    if prefer_mem_efficient:
        backends.append(SDPBackend.EFFICIENT_ATTENTION)
    if prefer_math:
        backends.append(SDPBackend.MATH)

    if not backends:
        return None

    return sdpa_kernel(backends, set_priority=set_priority)


__all__ = ["build_sdpa_context"]
