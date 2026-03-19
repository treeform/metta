from __future__ import annotations

from typing import Tuple

import torch
import torch.nn as nn
from cortex.stacks import CortexStack
from cortex.types import MaybeState


class SequenceClassifier(nn.Module):
    """Wraps a `CortexStack` with an embedding and classifier head.

    Inputs are either integer tokens `[B, T]` or feature sequences `[B, T, D]`.
    """

    def __init__(
        self,
        stack: CortexStack,
        *,
        vocab_size: int | None,
        d_hidden: int,
        n_classes: int,
        input_dim: int | None = None,
    ) -> None:
        super().__init__()
        if input_dim is not None:
            self.embed = None
            self.input_proj = nn.Linear(input_dim, d_hidden)
        else:
            if vocab_size is None:
                raise ValueError("vocab_size must be provided for token inputs")
            self.embed = nn.Embedding(vocab_size, d_hidden)
            self.input_proj = None
        self.stack = stack
        self.classifier = nn.Linear(d_hidden, n_classes)

    def forward(
        self, inputs: torch.Tensor, state: MaybeState | None = None
    ) -> Tuple[torch.Tensor, MaybeState]:  # logits, next_state
        if self.embed is not None:
            x = self.embed(inputs)  # [B, T, H]
        else:
            assert self.input_proj is not None
            if inputs.dim() == 2:
                inputs = inputs.unsqueeze(-1)
            x = self.input_proj(inputs)

        # Match stack dtype (e.g., bfloat16 stacks) to avoid matmul dtype mismatches.
        target_stack_dtype = next(self.stack.parameters()).dtype
        if x.dtype != target_stack_dtype:
            x = x.to(dtype=target_stack_dtype)

        y, next_state = self.stack(x, state)

        # Cast to classifier dtype before the output head.
        target_head_dtype = self.classifier.weight.dtype
        if y.dtype != target_head_dtype:
            y = y.to(dtype=target_head_dtype)
        # Last timestep pooling by default
        return self.classifier(y[:, -1, :]), next_state


__all__ = ["SequenceClassifier"]
