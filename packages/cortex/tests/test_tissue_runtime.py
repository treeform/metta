from __future__ import annotations

import math

import pytest
import torch
from cortex.tissue import TissueConfig, TissueFamilyConfig, TissueRuntime, build_tissue, init_tissue
from cortex.tissue.families import build_family_module
from tensordict import TensorDictBase


def _make_spec():
    return init_tissue(
        TissueConfig(
            width=4,
            height=4,
            hidden_size=8,
            families={
                "slstm": TissueFamilyConfig(family_type="slstm"),
                "axoncell": TissueFamilyConfig(family_type="axoncell"),
            },
            cell_mix={"slstm": 0.5, "axoncell": 0.5},
            patch_edges_per_cell=0,
            projection_region_shape=(2, 2),
            k_max=4,
            default_k=2,
            seed=11,
        )
    )


def test_tissue_runtime_forward_shape_and_state():
    runtime = build_tissue(_make_spec())
    assert isinstance(runtime, TissueRuntime)
    x = torch.randn(2, 5, 8)

    y, state = runtime(x, state=None, k=2)

    assert y.shape == x.shape
    assert state is not None
    assert "cells" in state.keys()
    assert state["cells"].shape == (2, runtime.coords.shape[0], runtime.hidden_size)
    assert "slstm" in state.keys()
    assert "axoncell" in state.keys()


def test_tissue_runtime_accepts_rowwise_k_tensor():
    stack = build_tissue(_make_spec())
    x = torch.randn(2, 4, 8)
    k = torch.tensor([1, 3], dtype=torch.long)

    y, _ = stack(x, state=None, k=k)

    assert y.shape == x.shape


def test_tissue_runtime_accepts_row_constant_bt_k_tensor():
    stack = build_tissue(_make_spec())
    x = torch.randn(2, 3, 8)
    k = torch.tensor([[1, 1, 1], [2, 2, 2]], dtype=torch.long)

    y, _ = stack(x, state=None, k=k)

    assert y.shape == x.shape


def test_tissue_stream_sequence_matches_repeated_steps_for_cells_and_state():
    runtime = build_tissue(_make_spec())
    assert isinstance(runtime, TissueRuntime)
    batch_size = 2
    time_steps = 4
    port_seq = torch.randn(batch_size, time_steps, runtime.input_cell_idx.numel(), runtime.hidden_size)

    y_seq, state_seq = runtime.forward_cells(port_input=port_seq, state=None, k=1, mode="stream")

    state_step = None
    step_outputs = []
    for step_idx in range(time_steps):
        y_step, state_step = runtime.forward_cells(
            port_input=port_seq[:, step_idx],
            state=state_step,
            k=1,
            mode="stream",
        )
        step_outputs.append(y_step)
    y_stream = torch.stack(step_outputs, dim=1)

    torch.testing.assert_close(y_seq, y_stream, rtol=0.0, atol=0.0)
    _assert_tissue_state_close(state_seq, state_step, rtol=0.0, atol=0.0)
    torch.testing.assert_close(state_seq["cells"], y_seq[:, -1], rtol=0.0, atol=0.0)


def test_tissue_stream_sequence_matches_repeated_steps_for_k_gt_one_and_resets():
    runtime = build_tissue(_make_spec())
    assert isinstance(runtime, TissueRuntime)
    batch_size = 2
    time_steps = 5
    port_seq = torch.randn(batch_size, time_steps, runtime.input_cell_idx.numel(), runtime.hidden_size)
    resets = torch.tensor(
        [
            [False, False, True, False, False],
            [False, True, False, False, True],
        ],
        dtype=torch.bool,
    )

    y_seq, state_seq = runtime.forward_cells(
        port_input=port_seq,
        state=None,
        resets=resets,
        k=2,
        mode="stream",
    )

    state_step = None
    step_outputs = []
    for step_idx in range(time_steps):
        y_step, state_step = runtime.forward_cells(
            port_input=port_seq[:, step_idx],
            state=state_step,
            resets=resets[:, step_idx],
            k=2,
            mode="stream",
        )
        step_outputs.append(y_step)
    y_stream = torch.stack(step_outputs, dim=1)

    torch.testing.assert_close(y_seq, y_stream, rtol=0.0, atol=0.0)
    _assert_tissue_state_close(state_seq, state_step, rtol=0.0, atol=0.0)
    torch.testing.assert_close(state_seq["cells"], y_seq[:, -1], rtol=0.0, atol=0.0)


def test_tissue_stream_chunking_matches_full_sequence_and_stores_cells():
    runtime = build_tissue(_make_spec())
    assert isinstance(runtime, TissueRuntime)
    port_seq = torch.randn(2, 6, runtime.input_cell_idx.numel(), runtime.hidden_size)

    y_full, state_full = runtime.forward_cells(port_input=port_seq, state=None, k=2, mode="stream")

    state_chunk = None
    chunks = []
    for start in (0, 2, 4):
        end = min(start + 2, port_seq.shape[1])
        y_chunk, state_chunk = runtime.forward_cells(
            port_input=port_seq[:, start:end],
            state=state_chunk,
            k=2,
            mode="stream",
        )
        chunks.append(y_chunk)
    y_chunked = torch.cat(chunks, dim=1)

    torch.testing.assert_close(y_full, y_chunked, rtol=0.0, atol=0.0)
    _assert_tissue_state_close(state_full, state_chunk, rtol=0.0, atol=0.0)
    torch.testing.assert_close(state_full["cells"], y_full[:, -1], rtol=0.0, atol=0.0)


def test_tissue_diffusion_stores_last_cell_snapshot():
    runtime = build_tissue(_make_spec())
    assert isinstance(runtime, TissueRuntime)
    port_seq = torch.randn(2, 4, runtime.input_cell_idx.numel(), runtime.hidden_size)

    y_diff, state_diff = runtime.forward_cells(port_input=port_seq, state=None, k=2, mode="diffusion")

    torch.testing.assert_close(state_diff["cells"], y_diff[:, -1], rtol=0.0, atol=0.0)


def test_tissue_defaults_to_single_attention_head():
    spec = init_tissue(TissueConfig(width=4, height=4, hidden_size=8))

    assert spec.config.num_heads == 1


def test_tissue_slstm_defaults_to_single_head():
    family = build_family_module(
        TissueFamilyConfig(family_type="slstm"),
        hidden_size=16,
        num_cells=2,
        init_noise_std=0.0,
    )

    assert family.num_heads == 1
    assert family.head_dim == 16


def test_tissue_slstm_respects_num_heads_override():
    family = build_family_module(
        TissueFamilyConfig(family_type="slstm", num_heads=4),
        hidden_size=16,
        num_cells=2,
        init_noise_std=0.0,
    )

    assert family.num_heads == 4
    assert family.head_dim == 4


def test_tissue_message_fast_path_matches_sparse_reference_2d():
    runtime = build_tissue(
        init_tissue(
            TissueConfig(
                width=5,
                height=4,
                hidden_size=8,
                families={"slstm": TissueFamilyConfig(family_type="slstm")},
                cell_mix={"slstm": 1.0},
                local_radius=2.5,
                projection_region_shape=(2, 2),
                input_band_width=1,
                output_band_width=1,
                wrap=True,
                conduction_speed=1.0,
                max_delay=4,
                seed=17,
            )
        )
    )
    assert isinstance(runtime, TissueRuntime)
    z_prev = torch.randn(2, 3, runtime.coords.shape[0], runtime.config.d_public)
    q = runtime.q_proj(runtime.slot_embed).view(runtime.coords.shape[0], runtime.head_dim)
    gathered_kv_weight = torch.cat(
        (
            runtime.k_weight.index_select(0, runtime.kv_group_id),
            runtime.v_weight.index_select(0, runtime.kv_group_id),
        ),
        dim=-1,
    )
    step_idx = torch.tensor([1, 3], dtype=torch.long)

    fast = runtime._compute_messages(
        z_prev,
        q=q,
        gathered_kv_weight=gathered_kv_weight,
        step_idx=step_idx,
    )
    reference = _reference_messages(
        runtime,
        z_prev,
        q=q,
        gathered_kv_weight=gathered_kv_weight,
        step_idx=step_idx,
    )

    torch.testing.assert_close(fast, reference, rtol=1e-5, atol=1e-5)


def test_tissue_message_fast_path_matches_sparse_reference_3d():
    runtime = build_tissue(
        init_tissue(
            TissueConfig(
                width=3,
                height=3,
                depth=2,
                hidden_size=4,
                families={"axoncell": TissueFamilyConfig(family_type="axoncell")},
                cell_mix={"axoncell": 1.0},
                local_radius=1.5,
                projection_region_shape=(1, 1, 1),
                input_band_width=1,
                output_band_width=1,
                wrap=False,
                seed=23,
            )
        )
    )
    assert isinstance(runtime, TissueRuntime)
    z_prev = torch.randn(2, 2, runtime.coords.shape[0], runtime.config.d_public)
    q = runtime.q_proj(runtime.slot_embed).view(runtime.coords.shape[0], runtime.head_dim)
    gathered_kv_weight = torch.cat(
        (
            runtime.k_weight.index_select(0, runtime.kv_group_id),
            runtime.v_weight.index_select(0, runtime.kv_group_id),
        ),
        dim=-1,
    )

    fast = runtime._compute_messages(
        z_prev,
        q=q,
        gathered_kv_weight=gathered_kv_weight,
        step_idx=2,
    )
    reference = _reference_messages(
        runtime,
        z_prev,
        q=q,
        gathered_kv_weight=gathered_kv_weight,
        step_idx=2,
    )

    torch.testing.assert_close(fast, reference, rtol=1e-5, atol=1e-5)


def test_tissue_stream_step_subset_messages_match_full_reference():
    runtime = build_tissue(
        init_tissue(
            TissueConfig(
                width=5,
                height=4,
                hidden_size=8,
                families={"slstm": TissueFamilyConfig(family_type="slstm")},
                cell_mix={"slstm": 1.0},
                local_radius=2.5,
                projection_region_shape=(2, 2),
                input_band_width=1,
                output_band_width=1,
                wrap=True,
                conduction_speed=1.0,
                max_delay=4,
                seed=17,
            )
        )
    )
    assert isinstance(runtime, TissueRuntime)
    z_prev_step = torch.randn(2, runtime.coords.shape[0], runtime.config.d_public)
    q = runtime.q_proj(runtime.slot_embed).view(runtime.coords.shape[0], runtime.head_dim)
    sender_kv_weight = torch.cat(
        (
            runtime.k_weight.index_select(0, runtime.kv_group_id),
            runtime.v_weight.index_select(0, runtime.kv_group_id),
        ),
        dim=-1,
    ).index_select(0, runtime.sender_cell_idx)
    k_all, v_all = runtime._project_sender_kv_step(z_prev_step, sender_kv_weight=sender_kv_weight)
    full_reference = _reference_messages_step(runtime, z_prev_step, q=q, step_idx=torch.tensor([1, 1]))

    recurrent_msg = runtime._compute_messages_step_subset(
        k_all,
        v_all,
        q_subset=q.index_select(0, runtime.recurrent_cell_idx),
        neighbor_idx=runtime.recurrent_neighbor_idx,
        neighbor_valid=runtime.recurrent_neighbor_valid,
        edge_distance=runtime.recurrent_edge_distance,
        edge_delay=runtime.recurrent_edge_delay,
        step_idx=1,
    )
    output_msg = runtime._compute_messages_step_subset(
        k_all,
        v_all,
        q_subset=q.index_select(0, runtime.output_cell_idx),
        neighbor_idx=runtime.output_neighbor_idx,
        neighbor_valid=runtime.output_neighbor_valid,
        edge_distance=runtime.output_edge_distance,
        edge_delay=runtime.output_edge_delay,
        step_idx=1,
    )

    torch.testing.assert_close(
        recurrent_msg,
        full_reference[:, runtime.recurrent_cell_idx, :],
        rtol=1e-5,
        atol=1e-5,
    )
    torch.testing.assert_close(
        output_msg,
        full_reference[:, runtime.output_cell_idx, :],
        rtol=1e-5,
        atol=1e-5,
    )


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA required for fused tissue message parity test")
def test_tissue_cuda_message_kernel_matches_reference_forward_and_backward():
    runtime = build_tissue(
        init_tissue(
            TissueConfig(
                width=5,
                height=4,
                hidden_size=8,
                families={"slstm": TissueFamilyConfig(family_type="slstm")},
                cell_mix={"slstm": 1.0},
                local_radius=2.5,
                projection_region_shape=(2, 2),
                input_band_width=1,
                output_band_width=1,
                wrap=True,
                conduction_speed=1.0,
                max_delay=4,
                seed=17,
            )
        )
    ).cuda()
    assert isinstance(runtime, TissueRuntime)

    z_prev_fast = torch.randn(2, 3, runtime.coords.shape[0], runtime.config.d_public, device="cuda", requires_grad=True)
    q_fast = (
        runtime.q_proj(runtime.slot_embed).view(runtime.coords.shape[0], runtime.head_dim).detach().requires_grad_(True)
    )
    gathered_fast = (
        torch.cat(
            (
                runtime.k_weight.index_select(0, runtime.kv_group_id),
                runtime.v_weight.index_select(0, runtime.kv_group_id),
            ),
            dim=-1,
        )
        .detach()
        .requires_grad_(True)
    )
    step_idx = torch.tensor([1, 3], dtype=torch.long, device="cuda")

    fast = runtime._compute_messages(
        z_prev_fast,
        q=q_fast,
        gathered_kv_weight=gathered_fast,
        step_idx=step_idx,
    )
    fast_loss = fast.square().mean()
    fast_grads = torch.autograd.grad(fast_loss, (z_prev_fast, q_fast, gathered_fast))

    z_prev_ref = z_prev_fast.detach().clone().requires_grad_(True)
    q_ref = q_fast.detach().clone().requires_grad_(True)
    gathered_ref = gathered_fast.detach().clone().requires_grad_(True)
    reference = _reference_messages(
        runtime,
        z_prev_ref,
        q=q_ref,
        gathered_kv_weight=gathered_ref,
        step_idx=step_idx,
    )
    reference_loss = reference.square().mean()
    reference_grads = torch.autograd.grad(reference_loss, (z_prev_ref, q_ref, gathered_ref))

    torch.testing.assert_close(fast, reference, rtol=1e-5, atol=1e-5)
    for fast_grad, ref_grad in zip(fast_grads, reference_grads, strict=True):
        torch.testing.assert_close(fast_grad, ref_grad, rtol=2e-4, atol=2e-4)


def _reference_messages(
    runtime: TissueRuntime,
    z_prev: torch.Tensor,
    *,
    q: torch.Tensor,
    gathered_kv_weight: torch.Tensor,
    step_idx: int | torch.Tensor,
) -> torch.Tensor:
    batch_size, time_steps, num_cells, _ = z_prev.shape
    kv_all = torch.einsum("btnd,ndm->btnm", z_prev, gathered_kv_weight).view(
        batch_size,
        time_steps,
        num_cells,
        runtime.head_dim + runtime.value_dim,
    )
    k_all, v_all = kv_all.split((runtime.head_dim, runtime.value_dim), dim=-1)
    k_neighbors = k_all[:, :, runtime.neighbor_idx, :]
    v_neighbors = v_all[:, :, runtime.neighbor_idx, :]
    q_neighbors = q.view(1, 1, num_cells, 1, runtime.head_dim)
    logits = (q_neighbors * k_neighbors).sum(dim=-1) / math.sqrt(float(runtime.head_dim))
    invalid_mask = ~runtime.neighbor_valid.view(1, 1, num_cells, -1)
    logits = logits.masked_fill(invalid_mask, float("-inf"))
    if float(runtime.config.distance_logit_scale) > 0.0:
        logits = logits - float(runtime.config.distance_logit_scale) * runtime.edge_distance.view(1, 1, num_cells, -1)
    if runtime.spec.anatomy.edge_delay is not None:
        if isinstance(step_idx, int):
            step_view = step_idx
        else:
            step_tensor = torch.as_tensor(step_idx, device=z_prev.device, dtype=runtime.edge_delay.dtype)
            if step_tensor.dim() == 1 and step_tensor.shape[0] == batch_size:
                step_view = step_tensor.view(batch_size, 1, 1, 1)
            elif step_tensor.dim() == 2 and step_tensor.shape == (batch_size, time_steps):
                step_view = step_tensor.view(batch_size, time_steps, 1, 1)
            else:
                raise ValueError(f"Unsupported step_idx shape {tuple(step_tensor.shape)}")
        logits = logits.masked_fill(runtime.edge_delay.view(1, 1, num_cells, -1) > step_view, float("-inf"))
    weights = torch.softmax(logits.to(dtype=torch.float32), dim=3).to(dtype=v_neighbors.dtype)
    weights = torch.where(runtime.neighbor_valid.view(1, 1, num_cells, -1), weights, torch.zeros_like(weights))
    msg_heads = (weights.unsqueeze(-1) * v_neighbors).sum(dim=3)
    return runtime.msg_out(msg_heads.reshape(batch_size, time_steps, num_cells, runtime.value_dim))


def _reference_messages_step(
    runtime: TissueRuntime,
    z_prev_step: torch.Tensor,
    *,
    q: torch.Tensor,
    step_idx: int | torch.Tensor,
) -> torch.Tensor:
    gathered_kv_weight = torch.cat(
        (
            runtime.k_weight.index_select(0, runtime.kv_group_id),
            runtime.v_weight.index_select(0, runtime.kv_group_id),
        ),
        dim=-1,
    )
    return _reference_messages(
        runtime,
        z_prev_step.unsqueeze(1),
        q=q,
        gathered_kv_weight=gathered_kv_weight,
        step_idx=step_idx,
    ).squeeze(1)


def _assert_tissue_state_close(
    actual: TensorDictBase,
    expected: TensorDictBase,
    *,
    rtol: float,
    atol: float,
) -> None:
    assert actual.keys() == expected.keys()
    torch.testing.assert_close(actual["cells"], expected["cells"], rtol=rtol, atol=atol)
    for family_name in actual.keys():
        if family_name == "cells":
            continue
        actual_family = actual[family_name]
        expected_family = expected[family_name]
        assert isinstance(actual_family, TensorDictBase)
        assert isinstance(expected_family, TensorDictBase)
        assert actual_family.keys() == expected_family.keys()
        for key in actual_family.keys():
            torch.testing.assert_close(actual_family[key], expected_family[key], rtol=rtol, atol=atol)
