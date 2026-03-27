from __future__ import annotations

from typing import Dict, Tuple

import torch
from cortex.fabric import FabricConfig, FabricFamilyConfig, build_fabric, init_fabric
from evaluations.stacks import build_axons_preup, build_slstm_postup

from .common import (
    BenchmarkCase,
    BenchmarkDefinition,
    BenchmarkSettings,
    ColumnSpec,
    measure_callable,
    register,
)

Config = Tuple[str, int, int, int, int, int, int]

CONFIGS: Tuple[Config, ...] = (
    ("mixed", 0, 5, 8, 8, 64, 256),
    ("mixed", 2, 5, 8, 8, 64, 256),
    ("mixed", 4, 5, 8, 8, 64, 256),
    ("axon", 2, 5, 8, 8, 64, 256),
    ("slstm", 2, 5, 8, 8, 64, 256),
    ("slstm", 2, 5, 8, 16, 64, 256),
    ("slstm_slow", 2, 5, 8, 16, 64, 256),
    ("mixed", 2, 7, 8, 8, 64, 256),
)


def _format_config(cfg: Config) -> str:
    family_mode, k, width, height, cell_hidden, batch, seq = cfg
    return f"(mode={family_mode}, k={k}, {width}x{height}, hc={cell_hidden}, B={batch}, T={seq})"


def _run_case(case: BenchmarkCase, settings: BenchmarkSettings) -> Dict[str, object]:
    family_mode, k, width, height, cell_hidden, batch, seq = case.values
    device = torch.device(settings.device)
    synchronize = device.type == "cuda"
    d_hidden = 128
    x = torch.randn(batch, seq, d_hidden, device=device, dtype=settings.dtype)

    slstm_stack = build_slstm_postup(d_hidden=d_hidden).to(device=device, dtype=settings.dtype).eval()
    axons_stack = build_axons_preup(d_hidden=d_hidden).to(device=device, dtype=settings.dtype).eval()
    fabric_stack = (
        _build_fabric_stack(
            family_mode=family_mode,
            k=k,
            width=width,
            height=height,
            cell_hidden=cell_hidden,
            d_hidden=d_hidden,
        )
        .to(device=device, dtype=settings.dtype)
        .eval()
    )

    def run_slstm():
        with torch.no_grad():
            return slstm_stack(x)

    def run_axons():
        with torch.no_grad():
            return axons_stack(x)

    def run_fabric():
        with torch.no_grad():
            return fabric_stack(x)

    _, slstm_dt = measure_callable(
        run_slstm,
        warmup=settings.warmup,
        iterations=settings.iterations,
        synchronize=synchronize,
    )
    _, axons_dt = measure_callable(
        run_axons,
        warmup=settings.warmup,
        iterations=settings.iterations,
        synchronize=synchronize,
    )
    _, fabric_dt = measure_callable(
        run_fabric,
        warmup=settings.warmup,
        iterations=settings.iterations,
        synchronize=synchronize,
    )

    tokens = batch * seq
    return {
        "fabric_ms": fabric_dt * 1000.0,
        "fabric_tok_s": tokens / fabric_dt,
        "slstm_ms": slstm_dt * 1000.0,
        "axons_ms": axons_dt * 1000.0,
        "vs_slstm": fabric_dt / slstm_dt if slstm_dt > 0 else None,
        "vs_axons": fabric_dt / axons_dt if axons_dt > 0 else None,
    }


def _build_fabric_stack(
    *,
    family_mode: str,
    k: int,
    width: int,
    height: int,
    cell_hidden: int,
    d_hidden: int,
) -> torch.nn.Module:
    if family_mode == "mixed":
        families = {
            "axoncell": FabricFamilyConfig(family_type="axoncell"),
            "slstm": FabricFamilyConfig(family_type="slstm"),
        }
        cell_mix = {"axoncell": 0.5, "slstm": 0.5}
    elif family_mode == "axon":
        families = {"axoncell": FabricFamilyConfig(family_type="axoncell")}
        cell_mix = {"axoncell": 1.0}
    elif family_mode == "slstm":
        families = {"slstm": FabricFamilyConfig(family_type="slstm")}
        cell_mix = {"slstm": 1.0}
    elif family_mode == "slstm_slow":
        families = {"slstm": FabricFamilyConfig(family_type="slstm", num_heads=4)}
        cell_mix = {"slstm": 1.0}
    else:
        raise ValueError(f"Unknown family_mode={family_mode}")

    cfg = FabricConfig(
        width=width,
        height=height,
        hidden_size=cell_hidden,
        families=families,
        cell_mix=cell_mix,
        cell_arrangement="x_bands",
        local_radius=2.5,
        distance_logit_scale=0.5,
        patch_edges_per_cell=0,
        input_band_width=2,
        output_band_width=1,
        readout_pool="flatten",
        wrap=True,
        k_max=max(4, k),
        default_k=k,
        projection_region_shape=(1, 2),
        use_family_cuda_streams=False,
        seed=7,
    )
    return build_fabric(init_fabric(cfg), d_hidden=d_hidden)


register(
    BenchmarkDefinition(
        key="fabric",
        title="Fabric vs small-stack forward throughput",
        description=(
            "Compare standalone fabric forward throughput against the existing sLSTM and Axons stack recipes "
            "on identical [B,T,H] inputs."
        ),
        configs=CONFIGS,
        format_config=_format_config,
        run_case=_run_case,
        columns=(
            ColumnSpec("fabric_ms", "Fabric (ms)", lambda v: f"{float(v):.3f}"),
            ColumnSpec("fabric_tok_s", "Fabric tok/s", lambda v: f"{float(v):.1f}"),
            ColumnSpec("slstm_ms", "sLSTM (ms)", lambda v: f"{float(v):.3f}"),
            ColumnSpec("axons_ms", "Axons (ms)", lambda v: f"{float(v):.3f}"),
            ColumnSpec("vs_slstm", "vs sLSTM", lambda v: f"{float(v):.2f}x"),
            ColumnSpec("vs_axons", "vs Axons", lambda v: f"{float(v):.2f}x"),
        ),
        default_warmup=3,
        default_iterations=10,
        notes=(
            "This benchmark is intentionally forward-only so it can compare fabric against the current small-stack "
            "recipes directly. The k=0 case measures the anatomy/message/readout floor with no recurrent family "
            "updates."
        ),
    )
)
