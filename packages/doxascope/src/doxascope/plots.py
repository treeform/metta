"""Visualization functions for behavior mode analysis."""

import os
from itertools import groupby

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from numpy.typing import NDArray
from pandas import DataFrame

VIEWING_ANGLES = [
    (30, 45),
    (30, 135),
    (30, 225),
    (60, 0),
]


def plot_3d_clusters(embedding: NDArray, labels: NDArray, title: str, output_path: str) -> None:
    cluster_ids = sorted(set(labels) - {-1})
    n_clusters = len(cluster_ids)
    noise_pct = (labels == -1).sum() / len(labels) * 100
    cmap_name = "tab10" if n_clusters <= 10 else "tab20"
    cmap = plt.colormaps.get_cmap(cmap_name).resampled(max(n_clusters, 1))

    fig = plt.figure(figsize=(16, 14))

    for panel_idx, (elev, azim) in enumerate(VIEWING_ANGLES, start=1):
        ax = fig.add_subplot(2, 2, panel_idx, projection="3d")

        noise_mask = labels == -1
        if noise_mask.any():
            ax.scatter(
                embedding[noise_mask, 0],
                embedding[noise_mask, 1],
                embedding[noise_mask, 2],
                c="lightgray",
                s=1,
                alpha=0.3,
                label="noise",
                rasterized=True,
            )

        for i, cl in enumerate(cluster_ids):
            mask = labels == cl
            ax.scatter(
                embedding[mask, 0],
                embedding[mask, 1],
                embedding[mask, 2],
                c=[cmap(i)],
                s=3,
                alpha=0.5,
                label=f"C{cl} (n={mask.sum()})",
                rasterized=True,
            )

        ax.view_init(elev=elev, azim=azim)
        ax.set_xlabel("T-SNE 1", fontsize=8)
        ax.set_ylabel("T-SNE 2", fontsize=8)
        ax.set_zlabel("T-SNE 3", fontsize=8)
        ax.set_title(f"elev={elev}, azim={azim}", fontsize=10)
        ax.tick_params(labelsize=7)

    fig.suptitle(
        f"{title}\n{n_clusters} clusters, {noise_pct:.1f}% noise",
        fontsize=13,
        y=0.98,
    )

    handles, leg_labels = fig.axes[0].get_legend_handles_labels()
    if n_clusters <= 15:
        fig.legend(
            handles,
            leg_labels,
            loc="lower center",
            ncol=min(n_clusters + 1, 6),
            markerscale=4,
            fontsize=8,
            framealpha=0.9,
        )

    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Wrote {output_path}")


def plot_cohens_d_heatmap(
    cohens_d_matrix: NDArray,
    feature_names: list[str],
    cluster_names: list[str],
    output_path: str,
) -> None:
    n_feats = len(feature_names)
    n_clusters = len(cluster_names)

    fig, ax = plt.subplots(figsize=(max(12, n_feats * 0.8), max(4, n_clusters * 0.6)))
    im = ax.imshow(cohens_d_matrix, aspect="auto", cmap="RdBu_r", vmin=-3, vmax=3)
    ax.set_xticks(range(n_feats))
    ax.set_xticklabels(feature_names, rotation=45, ha="right", fontsize=8)
    ax.set_yticks(range(n_clusters))
    ax.set_yticklabels(cluster_names, fontsize=8)
    ax.set_title("Cohen's d per Feature per Cluster", fontsize=12)
    fig.colorbar(im, ax=ax, label="Cohen's d")

    for i in range(n_clusters):
        for j in range(n_feats):
            val = cohens_d_matrix[i, j]
            if abs(val) > 0.5:
                ax.text(
                    j,
                    i,
                    f"{val:.1f}",
                    ha="center",
                    va="center",
                    fontsize=6,
                    color="white" if abs(val) > 1.5 else "black",
                )

    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Wrote {output_path}")


def _clean_feature_name(name):
    for prefix in ("stat_", "inventory_"):
        if name.startswith(prefix):
            name = name[len(prefix) :]
    return name.replace("_", " ").replace(".", " ")


def _categorize_features(feature_names, features_over_time):
    n_features = len(feature_names)

    omitted = []
    active = {}
    for i in range(n_features):
        col = features_over_time[:, i]
        if np.all(col == 0) or (np.ptp(col) == 0 and col[0] == 0):
            omitted.append(_clean_feature_name(feature_names[i]))
        else:
            active[i] = True

    position, inventory, binary_stats, continuous_stats, resource_flows = [], [], [], [], []

    for i in range(n_features):
        if i not in active:
            continue
        name = feature_names[i]
        col = features_over_time[:, i]
        display = _clean_feature_name(name)

        if "position" in name:
            position.append((display, i))
        elif name.startswith("inventory_"):
            inventory.append((display, i))
        elif name.startswith("stat_"):
            if ".gained" in name or ".lost" in name:
                resource_flows.append((display, i))
            else:
                unique_vals = np.unique(col)
                if len(unique_vals) <= 3 and np.max(col) <= 2:
                    binary_stats.append((display, i))
                else:
                    continuous_stats.append((display, i))
        else:
            continuous_stats.append((display, i))

    groups = []
    if position:
        groups.append(("Position", position))
    if inventory:
        groups.append(("Inventory", inventory))
    if resource_flows:
        groups.append(("Resource Flows", resource_flows))
    if continuous_stats:
        groups.append(("Activity Stats", continuous_stats))
    if binary_stats:
        groups.append(("Binary Stats", binary_stats))

    return groups, omitted


def _draw_cluster_strip(ax, x, cluster_labels):
    unique_clusters = sorted(set(cluster_labels) - {-1})
    if not unique_clusters:
        ax.text(
            0.5,
            0.5,
            "No cluster data",
            ha="center",
            va="center",
            transform=ax.transAxes,
            fontsize=9,
            color="#999999",
        )
        ax.set_yticks([])
        return

    cmap = plt.colormaps.get_cmap("tab10").resampled(max(max(unique_clusters) + 1, 1))

    for cluster_id, group in groupby(enumerate(cluster_labels), key=lambda t: t[1]):
        indices = [idx for idx, _ in group]
        start_idx, end_idx = indices[0], indices[-1]
        x_start = x[start_idx]
        x_end = x[end_idx]
        if start_idx > 0:
            x_start = (x[start_idx - 1] + x[start_idx]) / 2
        if end_idx < len(x) - 1:
            x_end = (x[end_idx] + x[end_idx + 1]) / 2
        color = cmap(int(cluster_id)) if cluster_id >= 0 else "#cccccc"
        ax.axvspan(x_start, x_end, color=color, alpha=0.5)

    handles = [Patch(facecolor=cmap(ci), alpha=0.5, label=f"C{ci}") for ci in unique_clusters]
    ax.set_ylabel("Cluster", fontsize=9, fontweight="bold")
    ax.set_yticks([])
    ax.legend(handles=handles, loc="upper right", fontsize=7)


def plot_agent_lifetime(
    features_over_time: NDArray,
    feature_names: list[str],
    timesteps: NDArray,
    cluster_labels: NDArray,
    agent_id: int | str,
    output_path: str,
) -> None:
    n_features = len(feature_names)
    T = len(timesteps)
    if T == 0:
        return

    x_raw = timesteps.astype(float)
    unique_ts, inverse = np.unique(x_raw, return_inverse=True)
    if len(unique_ts) < len(x_raw):
        deduped_features = np.zeros((len(unique_ts), n_features), dtype=np.float32)
        deduped_labels = np.zeros(len(unique_ts), dtype=cluster_labels.dtype)
        for i, _ts in enumerate(unique_ts):
            mask = inverse == i
            deduped_features[i] = features_over_time[mask].mean(axis=0)
            deduped_labels[i] = cluster_labels[mask][0]
        features_over_time = deduped_features
        cluster_labels = deduped_labels
        x = unique_ts
        T = len(x)
    else:
        x = x_raw

    groups, omitted = _categorize_features(feature_names, features_over_time)

    panel_specs = []
    for group_name, items in groups:
        h = 1.5 if len(items) > 1 else 1.0
        panel_specs.append((group_name, items, h))
    panel_specs.append(("Cluster", None, 0.6))

    n_panels = len(panel_specs)
    height_ratios = [h for _, _, h in panel_specs]
    total_h = sum(height_ratios) * 0.9 + 1.2

    fig, axes = plt.subplots(
        n_panels,
        1,
        figsize=(14, total_h),
        sharex=True,
        gridspec_kw={"height_ratios": height_ratios, "hspace": 0.15},
    )
    if n_panels == 1:
        axes = [axes]

    palette = plt.colormaps.get_cmap("tab10").colors

    for ax, (group_name, items, _h) in zip(axes, panel_specs, strict=False):
        if items is None:
            _draw_cluster_strip(ax, x, cluster_labels)
            continue

        for j, (display_name, col_idx) in enumerate(items):
            color = palette[j % len(palette)]
            ax.plot(
                x,
                features_over_time[:, col_idx],
                linewidth=0.8,
                alpha=0.85,
                color=color,
                label=display_name,
            )

        ax.set_ylabel(group_name, fontsize=7, fontweight="bold", labelpad=2)
        ax.tick_params(labelsize=6, length=2, pad=2)
        ax.margins(y=0.05)
        ax.grid(True, alpha=0.15, linewidth=0.5)

        if len(items) > 1:
            ax.legend(
                loc="upper right",
                fontsize=5.5,
                ncol=min(len(items), 4),
                framealpha=0.7,
                handlelength=1.2,
                columnspacing=0.8,
            )

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    axes[-1].set_xlabel("Timestep", fontsize=8, labelpad=2)

    fig.suptitle(f"Trajectory {agent_id}  ({T} steps)", fontsize=11, fontweight="bold", y=0.995)

    footer_parts = []
    if omitted:
        footer_parts.append(f"Omitted (all zero): {', '.join(omitted)}")
    footer_parts.append(output_path)
    footer_text = "\n".join(footer_parts)
    fig.text(
        0.01,
        -0.005,
        footer_text,
        fontsize=5,
        color="#888888",
        va="top",
        ha="left",
        fontstyle="italic",
    )

    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Wrote {output_path}")


def plot_summary(
    tsne_path: str,
    heatmap_path: str,
    stats_text: str,
    lifetime_paths: list[str],
    output_path: str,
) -> None:
    n_lifetime = len(lifetime_paths)
    n_rows = 2 + (1 if n_lifetime > 0 else 0)
    height_ratios = [3, 1] + ([2] if n_lifetime > 0 else [])

    fig = plt.figure(figsize=(20, 6 * n_rows))
    gs = fig.add_gridspec(n_rows, 2, height_ratios=height_ratios, hspace=0.3, wspace=0.1)

    if os.path.exists(tsne_path):
        ax_tsne = fig.add_subplot(gs[0, 0])
        img = mpimg.imread(tsne_path)
        ax_tsne.imshow(img)
        ax_tsne.axis("off")
        ax_tsne.set_title("T-SNE 3D Clusters", fontsize=12)

    if os.path.exists(heatmap_path):
        ax_hm = fig.add_subplot(gs[0, 1])
        img = mpimg.imread(heatmap_path)
        ax_hm.imshow(img)
        ax_hm.axis("off")
        ax_hm.set_title("Cohen's d Heatmap", fontsize=12)

    ax_text = fig.add_subplot(gs[1, :])
    ax_text.axis("off")
    ax_text.text(
        0.5,
        0.5,
        stats_text,
        transform=ax_text.transAxes,
        ha="center",
        va="center",
        fontsize=11,
        fontfamily="monospace",
        bbox=dict(boxstyle="round,pad=0.5", facecolor="lightyellow", edgecolor="gray"),
    )

    if n_lifetime > 0:
        n_cols = min(n_lifetime, 2)
        inner_gs = gs[2, :].subgridspec(1, n_cols, wspace=0.05)
        for i, lp in enumerate(lifetime_paths[:n_cols]):
            if os.path.exists(lp):
                ax = fig.add_subplot(inner_gs[0, i])
                img = mpimg.imread(lp)
                ax.imshow(img)
                ax.axis("off")

    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Wrote {output_path}")


def plot_sweep_results(results_df: DataFrame, output_path: str) -> None:
    df_nonzero = results_df[results_df["composite_score"] > 0].copy()
    if df_nonzero.empty:
        print("  No nonzero scores -- skipping sweep results plot.")
        return

    fig, ax = plt.subplots(figsize=(8, 5))
    perplexities = sorted(df_nonzero["perplexity"].unique())
    data_by_perp = [df_nonzero[df_nonzero["perplexity"] == p]["composite_score"].values for p in perplexities]

    ax.boxplot(
        data_by_perp,
        positions=range(len(perplexities)),
        widths=0.5,
        patch_artist=True,
        boxprops=dict(facecolor="lightblue", edgecolor="navy"),
        medianprops=dict(color="red", linewidth=2),
        whiskerprops=dict(color="navy"),
        capprops=dict(color="navy"),
        flierprops=dict(marker="o", markerfacecolor="gray", markersize=4, alpha=0.5),
    )

    rng = np.random.RandomState(42)
    for i, (p, vals) in enumerate(zip(perplexities, data_by_perp, strict=False)):
        jitter = rng.uniform(-0.15, 0.15, len(vals))
        passing_mask = df_nonzero[df_nonzero["perplexity"] == p]["passes_verification"].values
        ax.scatter(
            np.full(len(vals), i) + jitter,
            vals,
            c=["green" if v else "gray" for v in passing_mask],
            s=20,
            alpha=0.7,
            zorder=3,
            edgecolors="none",
        )

    ax.set_xticks(range(len(perplexities)))
    ax.set_xticklabels([str(int(p)) for p in perplexities])
    ax.set_xlabel("T-SNE Perplexity")
    ax.set_ylabel("Composite Score")
    ax.set_title("Composite Score vs. T-SNE Perplexity\n(green = passes verification)")
    ax.grid(axis="y", alpha=0.3)
    ax.set_ylim(bottom=0)

    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Wrote {output_path}")
