"""Behavior mode discovery: PCA -> T-SNE/UMAP 3D -> HDBSCAN -> Cohen's d -> KNN propagation."""

import json
from pathlib import Path

import numpy as np
from sklearn.cluster import HDBSCAN
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.neighbors import KNeighborsClassifier

from doxascope.schema import AgentRecord, ComponentMetadata, DoxascopeFile


def load_doxascope_json(
    data_dir: str,
    layer_key: str = "memory_vector",
    subsample_rate: int = 10,
    max_files: int = 0,
) -> tuple[np.ndarray, np.ndarray, list[str], dict]:
    """Load doxascope JSON files and extract activations, features, and metadata.

    Returns
    -------
    activations : ndarray (N, D)
    features : ndarray (N, F)
    feature_names : list[str]
    metadata : dict with trajectory_id, timestep, agent_id, component_metadata
    """
    data_dir = Path(data_dir)
    json_files = sorted(data_dir.glob("*.json"))
    if not json_files:
        raise FileNotFoundError(f"No JSON files found in {data_dir}")
    if max_files > 0:
        json_files = json_files[:max_files]

    all_activations: list[np.ndarray] = []
    all_features: list[np.ndarray] = []
    all_trajectory_ids: list[str] = []
    all_timesteps: list[int] = []
    all_agent_ids: list[int] = []
    feature_names: list[str] | None = None
    component_metadata: list[ComponentMetadata] | None = None

    for json_file in json_files:
        print(f"Loading {json_file.name}...", flush=True)
        with open(json_file) as f:
            raw_data = json.load(f)

        file_data = DoxascopeFile.model_validate(raw_data)

        if feature_names is None:
            feature_names = _discover_feature_names(file_data)

        if component_metadata is None:
            component_metadata = file_data.metadata.component_metadata

        trajectories: dict[tuple[str, int], list[tuple[int, np.ndarray, np.ndarray]]] = {}
        for timestep_data in file_data.timesteps:
            t_idx = timestep_data.timestep
            for agent in timestep_data.agents:
                activation = getattr(agent, layer_key, None)
                if activation is None:
                    continue

                feat_vec = _extract_features(agent, feature_names)
                traj_key = (json_file.stem, agent.agent_id)

                if traj_key not in trajectories:
                    trajectories[traj_key] = []
                trajectories[traj_key].append((t_idx, np.array(activation, dtype=np.float32), feat_vec))

        for traj_key, records in trajectories.items():
            records.sort(key=lambda x: x[0])
            subsampled = records[::subsample_rate]
            for t_idx, act, feat in subsampled:
                all_activations.append(act)
                all_features.append(feat)
                all_trajectory_ids.append(f"{traj_key[0]}_{traj_key[1]}")
                all_timesteps.append(t_idx)
                all_agent_ids.append(traj_key[1])

    if not all_activations:
        raise ValueError(f"No valid records found in {data_dir} with layer_key={layer_key}")

    activations = np.stack(all_activations)
    features = np.stack(all_features)
    metadata = {
        "trajectory_id": np.array(all_trajectory_ids),
        "timestep": np.array(all_timesteps, dtype=np.int64),
        "agent_id": np.array(all_agent_ids, dtype=np.int64),
        "component_metadata": (
            [{"name": c.name, "size": c.size} for c in component_metadata] if component_metadata else None
        ),
    }

    if feature_names is None:
        feature_names = []

    print(
        f"Loaded {len(activations)} records from {len(json_files)} file(s), "
        f"activations shape: {activations.shape}, features shape: {features.shape}"
    )
    return activations, features, feature_names, metadata


def _discover_feature_names(file_data: DoxascopeFile) -> list[str]:
    """Derive feature column names from metadata or first record fallback."""
    names = ["position_row", "position_col"]

    resource_names = file_data.metadata.resource_names
    if resource_names:
        for rn in resource_names:
            names.append(f"inventory_{rn}")
    else:
        inv_keys: set[str] = set()
        for timestep_data in file_data.timesteps:
            for agent in timestep_data.agents:
                inv_keys.update(agent.inventory.keys())
        for key in sorted(inv_keys):
            names.append(f"inventory_{key}")

    stat_keys = file_data.metadata.agent_stat_keys
    if stat_keys:
        for sk in stat_keys:
            names.append(f"stat_{sk}")
    else:
        for timestep_data in file_data.timesteps:
            for agent in timestep_data.agents:
                if agent.stats and isinstance(agent.stats, dict):
                    for sk in sorted(agent.stats.keys()):
                        names.append(f"stat_{sk}")
                    return names
            if len(names) > 2:
                break

    return names


def _extract_features(agent: AgentRecord, feature_names: list[str]) -> np.ndarray:
    """Build feature vector from one agent record."""
    values: list[float] = []
    for name in feature_names:
        if name == "position_row":
            values.append(float(agent.position[0]))
        elif name == "position_col":
            values.append(float(agent.position[1]))
        elif name.startswith("inventory_"):
            inv_key = name[len("inventory_") :]
            values.append(float(agent.inventory.get(inv_key, 0)))
        elif name.startswith("stat_"):
            stat_key = name[len("stat_") :]
            stats = agent.stats or {}
            values.append(float(stats.get(stat_key, 0)))
        else:
            values.append(0.0)
    return np.array(values, dtype=np.float32)


def filter_activations(
    activations: np.ndarray,
    metadata: dict,
    variance_threshold: float = 1e-6,
) -> tuple[np.ndarray, np.ndarray, str]:
    """Remove dead and shared-state dimensions from activation vectors.

    Returns
    -------
    filtered : ndarray (N, D')
    kept_dims : ndarray of original dimension indices that were kept
    filter_report : str
    """
    N, D = activations.shape

    dim_variance = activations.var(axis=0)
    alive_mask = dim_variance > variance_threshold
    n_dead = D - alive_mask.sum()

    alive_acts = activations[:, alive_mask].copy()

    timesteps = metadata["timestep"]
    traj_ids = metadata.get("trajectory_id")

    if traj_ids is not None:
        episode_keys = np.array([tid.rsplit("_", 1)[0] if "_" in str(tid) else str(tid) for tid in traj_ids])
    else:
        episode_keys = np.zeros(N, dtype=int)

    unique_groups: dict[tuple, list[int]] = {}
    for i in range(N):
        key = (episode_keys[i], int(timesteps[i]))
        if key not in unique_groups:
            unique_groups[key] = []
        unique_groups[key].append(i)

    n_groups_subtracted = 0
    for _key, indices in unique_groups.items():
        if len(indices) < 2:
            continue
        idx = np.array(indices)
        group_mean = alive_acts[idx].mean(axis=0, keepdims=True)
        alive_acts[idx] -= group_mean
        n_groups_subtracted += 1

    post_variance = alive_acts.var(axis=0)
    post_alive = post_variance > variance_threshold
    n_post_dead = (~post_alive).sum()

    filtered = alive_acts[:, post_alive]
    kept_dims_stage1 = np.where(alive_mask)[0]
    kept_dims = kept_dims_stage1[post_alive]

    component_metadata = metadata.get("component_metadata")
    report_lines = [
        f"Activation filtering: {D} -> {filtered.shape[1]} dimensions",
        f"  Dead dims removed (var < {variance_threshold:.0e}): {n_dead}",
        f"  Per-timestep agent mean subtracted from {n_groups_subtracted} groups",
        f"  Post-subtraction dead dims removed: {n_post_dead}",
        f"  Final: {filtered.shape[1]} informative dimensions",
    ]

    if component_metadata is not None:
        report_lines.append("  Per-component breakdown:")
        offset = 0
        for comp in component_metadata:
            s = comp["size"]
            comp_kept = np.sum((kept_dims >= offset) & (kept_dims < offset + s))
            if comp_kept > 0 or s >= 64:
                status = f"{comp_kept}/{s} dims kept"
                report_lines.append(f"    {comp['name']:<20} {status}")
            offset += s

    report = "\n".join(report_lines)
    return filtered, kept_dims, report


def run_pca(activations: np.ndarray, n_components: int, seed: int = 42) -> tuple[np.ndarray, PCA, float]:
    """Run PCA dimensionality reduction.

    Returns
    -------
    reduced : ndarray (N, n_components)
    pca_model : PCA
    explained_var : float (total explained variance ratio)
    """
    n_components = min(n_components, activations.shape[1], activations.shape[0])
    pca = PCA(n_components=n_components, random_state=seed)
    reduced = pca.fit_transform(activations)
    explained_var = pca.explained_variance_ratio_.sum()
    return reduced, pca, explained_var


def run_tsne_3d(activations: np.ndarray, perplexity: int, seed: int = 42, max_iter: int = 1000) -> np.ndarray:
    """Run T-SNE to produce a 3D embedding.

    Returns
    -------
    embedding : ndarray (N, 3)
    """
    tsne = TSNE(
        n_components=3,
        perplexity=perplexity,
        learning_rate="auto",
        max_iter=max_iter,
        random_state=seed,
        verbose=0,
    )
    return tsne.fit_transform(activations)


def run_umap_3d(
    activations: np.ndarray,
    n_neighbors: int = 30,
    min_dist: float = 0.1,
    seed: int = 42,
) -> np.ndarray:
    """Run UMAP to produce a 3D embedding. Imports umap lazily.

    Returns
    -------
    embedding : ndarray (N, 3)
    """
    import umap  # noqa: PLC0415

    reducer = umap.UMAP(
        n_components=3,
        n_neighbors=n_neighbors,
        min_dist=min_dist,
        random_state=seed,
    )
    return reducer.fit_transform(activations)


def run_hdbscan(embedding: np.ndarray, min_cluster_size: int, min_samples: int) -> tuple[np.ndarray, int, float]:
    """Run HDBSCAN clustering on an embedding.

    Returns
    -------
    labels : ndarray (N,)
    n_clusters : int
    noise_ratio : float
    """
    clusterer = HDBSCAN(min_cluster_size=min_cluster_size, min_samples=min_samples)
    labels = clusterer.fit_predict(embedding)
    unique = set(labels)
    n_clusters = len(unique - {-1})
    noise_ratio = (labels == -1).sum() / len(labels) if len(labels) > 0 else 0.0
    return labels, n_clusters, noise_ratio


def _normalized_entropy(counts: np.ndarray) -> float:
    """Compute normalized entropy (0-1) from an array of counts."""
    counts = counts[counts > 0]
    if len(counts) <= 1:
        return 0.0
    probs = counts / counts.sum()
    ent = -np.sum(probs * np.log(probs))
    max_ent = np.log(len(counts))
    return ent / max_ent if max_ent > 0 else 0.0


def compute_cluster_stats(
    features: np.ndarray,
    labels: np.ndarray,
    feature_names: list[str],
    metadata: dict,
    n_baselines: int = 50,
    seed: int = 42,
) -> dict:
    """Compute per-cluster feature statistics including Cohen's d.

    Returns
    -------
    dict with keys: cohens_d, step_entropy, agent_entropy, timestep_corr, cluster_stats
    """
    rng = np.random.RandomState(seed)
    unique_labels = sorted(set(labels) - {-1})
    N = len(features)
    n_features = features.shape[1]

    timesteps = metadata["timestep"]
    agent_ids = metadata["agent_id"]

    step_bins = np.digitize(
        timesteps,
        np.linspace(timesteps.min(), timesteps.max() + 1, 21),
    )

    stats: dict[int, dict] = {}
    cohens_d_matrix: list[np.ndarray] = []

    for label in unique_labels:
        mask = labels == label
        K = mask.sum()
        cluster_features = features[mask]
        cluster_means = cluster_features.mean(axis=0)

        baseline_means = np.zeros((n_baselines, n_features))
        for b in range(n_baselines):
            start = rng.randint(0, max(1, N - K))
            end = min(start + K, N)
            baseline_means[b] = features[start:end].mean(axis=0)

        baseline_mean_of_means = baseline_means.mean(axis=0)
        baseline_std = baseline_means.std(axis=0)
        cluster_std = cluster_features.std(axis=0)
        pooled_sd = np.sqrt((cluster_std**2 + baseline_std**2) / 2)
        with np.errstate(divide="ignore", invalid="ignore"):
            cohens_d = np.where(
                pooled_sd > 1e-8,
                (cluster_means - baseline_mean_of_means) / pooled_sd,
                0.0,
            )

        cluster_step_bins = step_bins[mask]
        step_counts = np.bincount(cluster_step_bins, minlength=21)[1:]
        step_ent = _normalized_entropy(step_counts)

        cluster_agents = agent_ids[mask]
        agent_counts = np.bincount(cluster_agents)
        agent_ent = _normalized_entropy(agent_counts)

        ts_std = timesteps.std()
        if ts_std > 1e-8 and K > 1 and K < N:
            membership = mask.astype(np.float64)
            timestep_corr = float(np.corrcoef(membership, timesteps.astype(np.float64))[0, 1])
        else:
            timestep_corr = 0.0

        top_idx = np.argsort(np.abs(cohens_d))[::-1]

        stats[label] = {
            "size": int(K),
            "means": cluster_means,
            "cohens_d": cohens_d,
            "top_features": top_idx,
            "step_entropy": step_ent,
            "agent_entropy": agent_ent,
            "timestep_corr": timestep_corr,
        }
        cohens_d_matrix.append(cohens_d)

    return {
        "cohens_d": np.array(cohens_d_matrix) if cohens_d_matrix else np.empty((0, n_features)),
        "step_entropy": {label: stats[label]["step_entropy"] for label in unique_labels},
        "agent_entropy": {label: stats[label]["agent_entropy"] for label in unique_labels},
        "timestep_corr": {label: stats[label]["timestep_corr"] for label in unique_labels},
        "cluster_stats": stats,
    }


def _cluster_count_factor(n: int) -> float:
    """Peaked factor: 1.0 for 2-8 clusters, drops outside."""
    if n <= 1:
        return 0.0
    if 2 <= n <= 8:
        return 1.0
    if n == 9:
        return 0.7
    if n == 10:
        return 0.4
    return 0.1


def score_config(
    labels: np.ndarray,
    features: np.ndarray,
    feature_names: list[str],
    metadata: dict,
    seed: int = 42,
) -> dict:
    """Score a clustering configuration.

    Returns
    -------
    dict with composite_score, passes_verification, and details.
    """
    unique_labels = sorted(set(labels) - {-1})
    N = len(labels)
    noise_ratio = (labels == -1).sum() / N if N > 0 else 1.0
    n_clusters = len(unique_labels)

    if n_clusters == 0:
        return {
            "composite_score": 0.0,
            "passes_verification": False,
            "details": {
                "n_clusters": 0,
                "noise_ratio": noise_ratio,
                "weighted_d": 0.0,
                "cluster_count_factor": 0.0,
                "entropy_factor": 0.0,
            },
        }

    stats_result = compute_cluster_stats(features, labels, feature_names, metadata, seed=seed)
    stats = stats_result["cluster_stats"]

    total_assigned = sum(stats[c]["size"] for c in unique_labels)

    weighted_d = 0.0
    for c in unique_labels:
        s = stats[c]
        top3_idx = s["top_features"][:3]
        mean_top3_d = np.abs(s["cohens_d"][top3_idx]).mean()
        weighted_d += (s["size"] / total_assigned) * mean_top3_d

    ccf = _cluster_count_factor(n_clusters)
    noise_factor = 1.0 - noise_ratio

    weighted_step_ent = 0.0
    weighted_agent_ent = 0.0
    min_step_ent = 1.0
    min_agent_ent = 1.0
    for c in unique_labels:
        s = stats[c]
        w = s["size"] / total_assigned
        weighted_step_ent += w * s["step_entropy"]
        weighted_agent_ent += w * s["agent_entropy"]
        min_step_ent = min(min_step_ent, s["step_entropy"])
        min_agent_ent = min(min_agent_ent, s["agent_entropy"])

    entropy_factor = (weighted_step_ent + weighted_agent_ent) / 2.0
    composite_score = weighted_d * ccf * noise_factor * entropy_factor

    passes = (
        2 <= n_clusters <= 8 and noise_ratio < 0.30 and weighted_d > 0.8 and min_step_ent > 0.4 and min_agent_ent > 0.4
    )

    return {
        "composite_score": composite_score,
        "passes_verification": passes,
        "details": {
            "n_clusters": n_clusters,
            "noise_ratio": noise_ratio,
            "noise_pct": noise_ratio * 100,
            "weighted_d": weighted_d,
            "cluster_count_factor": ccf,
            "entropy_factor": entropy_factor,
            "min_step_entropy": min_step_ent,
            "min_agent_entropy": min_agent_ent,
        },
        "stats": stats,
    }


def propagate_labels_knn(
    pca_model: PCA,
    sub_activations: np.ndarray,
    sub_labels: np.ndarray,
    full_activations: np.ndarray,
    k: int = 5,
) -> np.ndarray:
    """Propagate cluster labels to full dataset via KNN in PCA space.

    Parameters
    ----------
    pca_model : PCA
        Fitted PCA model used for the subsample.
    sub_activations : ndarray (M, D)
        Raw activations for the subsampled, non-noise points.
    sub_labels : ndarray (M,)
        Cluster labels for those points (no -1 values).
    full_activations : ndarray (N, D)
        Full activation matrix to predict labels for.
    k : int
        Number of nearest neighbors.

    Returns
    -------
    full_labels : ndarray (N,)
    """
    sub_pca = pca_model.transform(sub_activations)
    full_pca = pca_model.transform(full_activations)
    k_actual = min(k, len(sub_labels))
    knn = KNeighborsClassifier(n_neighbors=k_actual, n_jobs=-1)
    knn.fit(sub_pca, sub_labels)
    return knn.predict(full_pca)


def _compute_transition_rate(labels: np.ndarray, metadata: dict) -> float:
    """Compute the fraction of consecutive within-trajectory steps where the label changes."""
    traj_ids = metadata["trajectory_id"]
    timesteps = metadata["timestep"]

    total_transitions = 0
    total_consecutive = 0

    unique_trajs = np.unique(traj_ids)
    for traj in unique_trajs:
        mask = traj_ids == traj
        traj_steps = timesteps[mask]
        traj_labels = labels[mask]
        order = np.argsort(traj_steps)
        traj_labels = traj_labels[order]

        if len(traj_labels) < 2:
            continue
        transitions = np.sum(traj_labels[1:] != traj_labels[:-1])
        total_transitions += transitions
        total_consecutive += len(traj_labels) - 1

    return total_transitions / total_consecutive if total_consecutive > 0 else 0.0
