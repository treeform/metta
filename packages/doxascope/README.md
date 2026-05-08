# Doxascope

Behavior-mode discovery from agent memory vectors.

Doxascope finds distinct behavioral modes (e.g., "exploring", "fighting", "gathering") in trained RL agents by analyzing their internal memory vectors. It provides statistical evidence for what makes each mode distinct.

## Pipeline

1. **Load** — Read per-timestep memory vectors from doxascope JSON files
2. **Filter** — Remove dead and shared-state dimensions
3. **PCA** — Reduce to manageable dimensionality
4. **Embed** — T-SNE or UMAP to 3D for visualization and clustering
5. **Cluster** — HDBSCAN sweep to find natural groupings
6. **Profile** — Cohen's d effect sizes against behavioral features
7. **Propagate** — KNN label propagation from clustered subsample to full dataset

## Installation

Installed automatically as part of the metta workspace. For standalone use:

```bash
pip install -e packages/doxascope
# With UMAP support:
pip install -e "packages/doxascope[umap]"
```

## Usage

### CLI

```bash
# Run the full pipeline on collected data
doxascope behavior-modes /path/to/doxascope/json/files/

# With UMAP instead of T-SNE
doxascope behavior-modes /path/to/data --embedding-method umap

# Custom sweep parameters
doxascope behavior-modes /path/to/data \
    --pca-dims 20,30,50 \
    --perplexity 15,30,50 \
    --min-cluster-size 50,100,200
```

### Python API

```python
from doxascope.analysis import load_doxascope_json, filter_activations, run_pca, run_hdbscan
from doxascope.plots import plot_3d_clusters, plot_cohens_d_heatmap

# Load data
activations, features, feature_names, metadata = load_doxascope_json("path/to/data/")

# Filter and reduce
filtered, kept_dims, report = filter_activations(activations, metadata)
reduced, pca_model, explained_var = run_pca(filtered, n_components=30)

# Cluster
from doxascope.analysis import run_tsne_3d
embedding = run_tsne_3d(reduced, perplexity=30)
labels, n_clusters, noise_ratio = run_hdbscan(embedding, min_cluster_size=100, min_samples=10)
```

## Output

Results are saved to `train_dir/doxascope/results/<data_dir_name>/`:

- `summary.png` — Multi-panel overview
- `tsne_3d_clusters.png` — 3D cluster visualization
- `cohens_d_heatmap.png` — Feature effect sizes per cluster
- `sweep_results.csv` — All configurations scored
- `cluster_labels.npy` — Per-sample cluster assignments
- `trajectory_*_lifetime.png` — Agent behavior over time

## Dependencies

Core: numpy, scikit-learn, matplotlib, pandas, pydantic

Optional: umap-learn (for UMAP embeddings)

No dependencies on metta, mettagrid, or torch.
