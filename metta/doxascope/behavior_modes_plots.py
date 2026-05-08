"""Visualization functions — thin re-export from packages/doxascope.

All plotting logic now lives in the `doxascope` package.
"""

from doxascope.plots import (
    plot_3d_clusters,
    plot_agent_lifetime,
    plot_cohens_d_heatmap,
    plot_summary,
    plot_sweep_results,
)

__all__ = [
    "plot_3d_clusters",
    "plot_agent_lifetime",
    "plot_cohens_d_heatmap",
    "plot_summary",
    "plot_sweep_results",
]
