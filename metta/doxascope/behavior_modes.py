"""Behavior mode discovery pipeline — thin re-export from packages/doxascope.

All analysis logic now lives in the `doxascope` package. This module re-exports
the public API so existing callers (e.g. the experiment scripts in experiments/)
continue to work without changes.
"""

from doxascope.analysis import (
    compute_cluster_stats,
    filter_activations,
    load_doxascope_json,
    propagate_labels_knn,
    run_hdbscan,
    run_pca,
    run_tsne_3d,
    run_umap_3d,
    score_config,
)
from doxascope.pipeline import run_behavior_modes

__all__ = [
    "compute_cluster_stats",
    "filter_activations",
    "load_doxascope_json",
    "propagate_labels_knn",
    "run_behavior_modes",
    "run_hdbscan",
    "run_pca",
    "run_tsne_3d",
    "run_umap_3d",
    "score_config",
]
