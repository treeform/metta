from __future__ import annotations

import logging
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

import torch
from torch.autograd import Function
from torch.utils.cpp_extension import _get_build_directory, load

if not TYPE_CHECKING:
    from torch._dynamo import disable
else:
    from typing import TypeVar

    _F = TypeVar("_F", bound=Callable)

    def disable(fn: _F) -> _F:  # type: ignore[misc]
        return fn


logger = logging.getLogger(__name__)

_STALE_LOCK_MAX_AGE_SEC = 15 * 60
_LOCK_RACE_RETRY_COUNT = 5
_LOCK_RACE_RETRY_SEC = 0.2
_EXTENSION_NAME = "glp_discounted_sum"
_SOURCE_DIR = Path(__file__).resolve().parents[1] / "extensions" / "cuda"
_ext = None


def _build_dir(name: str) -> Path:
    return Path(_get_build_directory(name, verbose=False))


def _extension_path(name: str) -> Path:
    return _build_dir(name) / f"{name}.so"


def _is_partial_extension_import_error(name: str, exc: ImportError) -> bool:
    return "file too short" in str(exc) and str(_extension_path(name)) in str(exc)


@contextmanager
def _host_build_lock(name: str):
    if fcntl is None:
        yield
        return

    build_dir = _build_dir(name)
    build_dir.mkdir(parents=True, exist_ok=True)
    lock_path = build_dir / f"{name}.host.lock"
    with lock_path.open("w") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)


def _maybe_clear_stale_lock(name: str) -> None:
    build_dir = _build_dir(name)
    lock_path = build_dir / "lock"
    if not lock_path.exists():
        return

    extension_path = _extension_path(name)
    if extension_path.exists():
        logger.warning(
            "Removing torch extension lock for %s at %s because compiled extension %s already exists",
            name,
            lock_path,
            extension_path,
        )
        lock_path.unlink(missing_ok=True)
        return

    try:
        lock_age_sec = time.time() - lock_path.stat().st_mtime
    except FileNotFoundError:
        return

    if lock_age_sec <= _STALE_LOCK_MAX_AGE_SEC:
        return

    logger.warning(
        "Removing old torch extension lock for %s at %s (age %.1fs)",
        name,
        lock_path,
        lock_age_sec,
    )
    lock_path.unlink(missing_ok=True)


def _safe_load_extension(
    *,
    name: str,
    sources: list[str],
    extra_cflags: list[str] | None = None,
    extra_cuda_cflags: list[str] | None = None,
    extra_include_paths: list[str] | None = None,
    verbose: bool = False,
) -> Any:
    with _host_build_lock(name):
        for attempt in range(_LOCK_RACE_RETRY_COUNT):
            _maybe_clear_stale_lock(name)
            try:
                return load(
                    name=name,
                    sources=sources,
                    extra_cflags=extra_cflags,
                    extra_cuda_cflags=extra_cuda_cflags,
                    extra_include_paths=extra_include_paths,
                    build_directory=None,
                    verbose=verbose,
                )
            except FileNotFoundError as exc:
                if Path(exc.filename or "").name != "lock" or attempt + 1 >= _LOCK_RACE_RETRY_COUNT:
                    raise
                logger.warning(
                    "Retrying torch extension load for %s after transient lock-file race (%d/%d)",
                    name,
                    attempt + 1,
                    _LOCK_RACE_RETRY_COUNT,
                )
                time.sleep(_LOCK_RACE_RETRY_SEC)
            except ImportError as exc:
                if not _is_partial_extension_import_error(name, exc) or attempt + 1 >= _LOCK_RACE_RETRY_COUNT:
                    raise
                logger.warning(
                    "Retrying torch extension load for %s after partial extension import race (%d/%d)",
                    name,
                    attempt + 1,
                    _LOCK_RACE_RETRY_COUNT,
                )
                time.sleep(_LOCK_RACE_RETRY_SEC)
    raise AssertionError("safe_load_extension retry loop exited unexpectedly")


def _flatten_tree(tree):
    if isinstance(tree, (tuple, list)):
        values = []
        for value in tree:
            values.extend(_flatten_tree(value))
        return values
    return [tree]


def _none_tree(tree):
    if isinstance(tree, tuple):
        return tuple(_none_tree(value) for value in tree)
    if isinstance(tree, list):
        return [_none_tree(value) for value in tree]
    return None


def _autograd_function_vmap_passthrough(op_name: str, forward_fn: Callable, in_dims, *args):
    if any(dim is not None for dim in _flatten_tree(in_dims)):
        raise RuntimeError(
            f"{op_name} expects vmapped inputs to be folded into native kernel dimensions before launch."
        )
    outputs = forward_fn(*args)
    return outputs, _none_tree(outputs)


def _load_ext():
    global _ext
    if _ext is not None:
        return _ext

    sources = [
        os.fspath(_SOURCE_DIR / "discounted_sum_binding.cpp"),
        os.fspath(_SOURCE_DIR / "discounted_sum_kernels.cu"),
    ]
    _ext = _safe_load_extension(
        name=_EXTENSION_NAME,
        sources=sources,
        extra_cflags=["-O3"],
        extra_cuda_cflags=["-O3", "-Xptxas", "-O3"],
        verbose=False,
    )
    return _ext


def prewarm_discounted_sum_cuda() -> None:
    _load_ext()


def _prepare_start_state(start_state: torch.Tensor, x: torch.Tensor) -> tuple[torch.Tensor, tuple[int, ...]]:
    broadcast_shape = x.shape[1:]
    aligned = start_state
    for _ in range(len(broadcast_shape) - start_state.dim()):
        aligned = aligned.unsqueeze(-1)
    if tuple(aligned.shape) != tuple(broadcast_shape):
        aligned = aligned.expand(broadcast_shape)
    return aligned.contiguous(), tuple(aligned.shape)


class _DiscountedSumCUDA(Function):
    @staticmethod
    def forward(start_state: torch.Tensor, x: torch.Tensor, discounts: torch.Tensor) -> torch.Tensor:
        ext = _load_ext()
        if ext is None:
            raise RuntimeError("GLP discounted-sum CUDA extension unavailable")

        x_contig = x.contiguous()
        discounts_contig = discounts.contiguous()

        orig_dtype = x_contig.dtype
        acc_dtype = torch.float32 if orig_dtype in (torch.float16, torch.bfloat16) else orig_dtype

        x_acc = x_contig.to(acc_dtype)
        discounts_acc = discounts_contig.to(acc_dtype)
        start_state_acc = start_state.to(acc_dtype)

        start_aligned_acc, _ = _prepare_start_state(start_state_acc, x_acc)
        start_flat = start_aligned_acc.reshape(-1).contiguous()

        time_steps = x_acc.shape[0]
        feature_size = start_flat.numel()
        x_flat = x_acc.view(time_steps, feature_size)
        discounts_flat = discounts_acc.view(time_steps, feature_size)

        output_flat = ext.discounted_sum_forward(start_flat, x_flat, discounts_flat)
        return output_flat.view_as(x_acc).to(orig_dtype)

    @staticmethod
    def setup_context(ctx, inputs, output):
        start_state, x, discounts = inputs

        x_contig = x.contiguous()
        discounts_contig = discounts.contiguous()
        orig_dtype = output.dtype
        acc_dtype = torch.float32 if orig_dtype in (torch.float16, torch.bfloat16) else orig_dtype

        x_acc = x_contig.to(acc_dtype)
        discounts_acc = discounts_contig.to(acc_dtype)
        start_state_acc = start_state.to(acc_dtype)
        start_aligned_acc, broadcast_shape = _prepare_start_state(start_state_acc, x_acc)

        ctx.save_for_backward(
            start_aligned_acc.reshape(-1).contiguous(),
            discounts_acc.view(x_acc.shape[0], -1),
            output.to(acc_dtype).contiguous().view(x_acc.shape[0], -1),
        )
        ctx.start_shape = start_state.shape
        ctx.broadcast_shape = broadcast_shape
        ctx.x_shape = x_contig.shape
        ctx.orig_dtype = orig_dtype

    @staticmethod
    def backward(ctx, grad_output: torch.Tensor):
        ext = _load_ext()
        if ext is None:
            raise RuntimeError("GLP discounted-sum CUDA extension unavailable")

        start_flat, discounts_flat, output_flat = ctx.saved_tensors
        grad_flat = grad_output.contiguous().view(ctx.x_shape[0], -1)

        orig_dtype = ctx.orig_dtype
        grad_flat_acc = grad_flat.to(torch.float32) if orig_dtype in (torch.float16, torch.bfloat16) else grad_flat

        grad_start_flat, grad_x_flat, grad_discounts_flat = ext.discounted_sum_backward(
            grad_flat_acc,
            discounts_flat,
            output_flat,
            start_flat,
        )

        grad_start_broadcast = grad_start_flat.view(ctx.broadcast_shape)
        if orig_dtype in (torch.float16, torch.bfloat16):
            grad_start = torch.ops.aten.sum_to_size(grad_start_broadcast.to(orig_dtype), ctx.start_shape)
            grad_x = grad_x_flat.view(ctx.x_shape).to(orig_dtype)
            grad_discounts = grad_discounts_flat.view(ctx.x_shape).to(orig_dtype)
        else:
            grad_start = torch.ops.aten.sum_to_size(grad_start_broadcast, ctx.start_shape)
            grad_x = grad_x_flat.view(ctx.x_shape)
            grad_discounts = grad_discounts_flat.view(ctx.x_shape)

        return grad_start, grad_x, grad_discounts

    @staticmethod
    def vmap(info, in_dims, *args):
        return _autograd_function_vmap_passthrough("discounted_sum_cuda", _DiscountedSumCUDA.forward, in_dims, *args)


@disable
def discounted_sum_cuda(start_state: torch.Tensor, x: torch.Tensor, discounts: torch.Tensor) -> torch.Tensor:
    """Apply the glp-local CUDA discounted-sum kernel."""
    return _DiscountedSumCUDA.apply(start_state, x, discounts)


__all__ = ["discounted_sum_cuda", "prewarm_discounted_sum_cuda"]
