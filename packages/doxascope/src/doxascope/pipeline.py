"""Orchestrator that chains the full behavior modes pipeline.

Loads data, filters, runs PCA -> embedding -> HDBSCAN sweep, scores configs,
generates plots. This is the main entry point called by the CLI.
"""

import csv
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import product
from pathlib import Path

import numpy as np


def run_behavior_modes(args) -> None:
    """Run the full behavior-mode discovery pipeline.

    Parameters
    ----------
    args : argparse.Namespace
        CLI arguments with data_dir, layer, subsample, pca_dims, perplexity,
        min_cluster_size, min_samples, knn_k, num_agents, output_dir, seed,
        top_configs, tsne_max_iter, n_jobs, embedding_method, umap_n_neighbors,
        umap_min_dist, max_files, no_filter, save_all_plots.
    """
    from doxascope.analysis import (  # noqa: PLC0415
        filter_activations,
        load_doxascope_json,
        propagate_labels_knn,
        run_hdbscan,
        run_pca,
        run_tsne_3d,
        run_umap_3d,
    )
    from doxascope.plots import (  # noqa: PLC0415
        plot_3d_clusters,
        plot_agent_lifetime,
        plot_cohens_d_heatmap,
        plot_summary,
        plot_sweep_results,
    )

    pca_dims_list = [int(x) for x in args.pca_dims.split(",")]
    perplexity_list = [int(x) for x in args.perplexity.split(",")]
    mcs_list = [int(x) for x in args.min_cluster_size.split(",")]
    ms_list = [int(x) for x in args.min_samples.split(",")]

    output_dir = args.output_dir
    if output_dir is None:
        dir_name = Path(args.data_dir).name
        output_dir = os.path.join("train_dir", "doxascope", "results", dir_name)
    os.makedirs(output_dir, exist_ok=True)

    n_jobs = args.n_jobs
    if n_jobs <= 0:
        n_jobs = max(1, os.cpu_count() // 2)

    embedding_method = getattr(args, "embedding_method", "tsne")
    umap_n_neighbors = getattr(args, "umap_n_neighbors", 30)
    umap_min_dist = getattr(args, "umap_min_dist", 0.1)

    print(f"Output directory: {output_dir}")
    print(f"Embedding method: {embedding_method}")
    print(f"Parallel workers: {n_jobs}")

    # Step 1: Load data
    print("\n[1/8] Loading data...", flush=True)
    max_files = getattr(args, "max_files", 0)
    raw_activations, features, feature_names, metadata = load_doxascope_json(
        args.data_dir,
        layer_key=args.layer,
        subsample_rate=args.subsample,
        max_files=max_files,
    )
    N = len(raw_activations)
    print(f"  {N} records, {raw_activations.shape[1]}D activations, {len(feature_names)} features")

    # Step 2: Filter activations
    print("\n[2/8] Filtering activations (removing dead/shared dims)...", flush=True)
    no_filter = getattr(args, "no_filter", False)
    if no_filter:
        activations = raw_activations
        print("  Filtering disabled (--no-filter)")
    else:
        activations, kept_dims, filter_report = filter_activations(raw_activations, metadata)
        print(f"  {filter_report}")

    # Step 3: PCA reductions
    print("\n[3/8] Computing PCA reductions...", flush=True)
    pca_cache = {}
    pca_model_cache = {}
    for dims in pca_dims_list:
        reduced, pca_model, explained = run_pca(activations, dims, seed=args.seed)
        pca_cache[dims] = reduced
        pca_model_cache[dims] = pca_model
        print(f"  PCA {dims}D: {explained:.1%} variance explained")

    # Step 4: Embeddings
    print("\n[4/8] Computing 3D embeddings...", flush=True)
    embedding_cache = {}

    if embedding_method == "umap":
        for pca_d in pca_dims_list:
            emb = run_umap_3d(
                pca_cache[pca_d],
                n_neighbors=umap_n_neighbors,
                min_dist=umap_min_dist,
                seed=args.seed,
            )
            embedding_cache[(pca_d, 0)] = emb
            print(f"  Done: UMAP PCA={pca_d}D", flush=True)
    else:
        tsne_jobs = []
        for pca_d in pca_dims_list:
            for perp in perplexity_list:
                if perp >= pca_cache[pca_d].shape[0]:
                    print(f"  Skipping perp={perp} (>= n_samples={pca_cache[pca_d].shape[0]})")
                    continue
                tsne_jobs.append((pca_d, perp))

        if not tsne_jobs:
            print("  No valid T-SNE configs (all perplexities >= n_samples). Skipping.", flush=True)
        else:
            n_workers = min(len(tsne_jobs), n_jobs)
            print(f"  {len(tsne_jobs)} T-SNE fits with {n_workers} workers...", flush=True)

            def _fit_tsne(pca_d, perp):
                return run_tsne_3d(
                    pca_cache[pca_d],
                    perp,
                    seed=args.seed,
                    max_iter=args.tsne_max_iter,
                )

            with ThreadPoolExecutor(max_workers=n_workers) as pool:
                futures = {pool.submit(_fit_tsne, pca_d, perp): (pca_d, perp) for pca_d, perp in tsne_jobs}
                for fut in as_completed(futures):
                    key = futures[fut]
                    embedding_cache[key] = fut.result()
                    print(f"  Done: PCA={key[0]}D, perplexity={key[1]}", flush=True)

    # Step 5: HDBSCAN sweep
    print("\n[5/8] Running HDBSCAN sweep...", flush=True)
    results = []

    if embedding_method == "umap":
        grid = list(product(pca_dims_list, [0], mcs_list, ms_list))
    else:
        grid = list(product(pca_dims_list, perplexity_list, mcs_list, ms_list))

    for pca_d, perp, mcs, ms in grid:
        if ms > mcs:
            continue
        key = (pca_d, perp)
        if key not in embedding_cache:
            continue
        emb = embedding_cache[key]
        labels, n_cl, noise_r = run_hdbscan(emb, mcs, ms)
        from doxascope.analysis import score_config  # noqa: PLC0415

        score_result = score_config(labels, features, feature_names, metadata, seed=args.seed)

        cluster_stats = score_result.get("stats", {})
        max_ts_corr = max(
            (abs(s.get("timestep_corr", 0.0)) for s in cluster_stats.values()),
            default=0.0,
        )
        row = {
            "pca_dims": pca_d,
            "perplexity": perp,
            "min_cluster_size": mcs,
            "min_samples": ms,
            "n_clusters": score_result["details"]["n_clusters"],
            "noise_pct": score_result["details"].get("noise_pct", noise_r * 100),
            "weighted_d": score_result["details"]["weighted_d"],
            "entropy_factor": score_result["details"]["entropy_factor"],
            "composite_score": score_result["composite_score"],
            "max_timestep_corr": max_ts_corr,
            "passes_verification": score_result["passes_verification"],
        }
        results.append((score_result["composite_score"], row, score_result, labels, key))

    results.sort(key=lambda x: x[0], reverse=True)
    print(f"  {len(results)} configurations evaluated")

    # Step 5b: Save per-config plots
    save_all_plots = getattr(args, "save_all_plots", False)
    if save_all_plots and results:
        print("\n[5b/8] Saving per-config plots...", flush=True)
        per_config_dir = os.path.join(output_dir, "per_config")
        os.makedirs(per_config_dir, exist_ok=True)
        for rank, (score, row, score_result, labels, key) in enumerate(results, 1):
            pca_d, perp = key
            mcs = row["min_cluster_size"]
            ms = row["min_samples"]
            n_cl = row["n_clusters"]
            if n_cl == 0:
                continue
            tag = f"pca{pca_d}_perp{perp}_mcs{mcs}_ms{ms}"
            config_str = f"#{rank}: PCA={pca_d}, perp={perp}, MCS={mcs}, MS={ms} | score={score:.3f}"
            emb = embedding_cache[key]
            tsne_path = os.path.join(per_config_dir, f"tsne_{tag}.png")
            plot_3d_clusters(emb, labels, config_str, tsne_path)
            stats = score_result.get("stats", {})
            if stats:
                cluster_ids = sorted(stats.keys())
                d_matrix = np.array([stats[c]["cohens_d"] for c in cluster_ids])
                cluster_names = [f"C{c} (n={stats[c]['size']})" for c in cluster_ids]
                hm_path = os.path.join(per_config_dir, f"cohens_d_{tag}.png")
                plot_cohens_d_heatmap(d_matrix, feature_names, cluster_names, hm_path)

    # Step 6: Save sweep results CSV
    print("\n[6/8] Saving sweep results...", flush=True)
    csv_path = os.path.join(output_dir, "sweep_results.csv")
    if results:
        fieldnames = list(results[0][1].keys())
        with open(csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for _, row, _, _, _ in results:
                writer.writerow(row)
        print(f"  Wrote {csv_path}")

    # Print top configs
    print(f"\n  Top {min(args.top_configs, len(results))} configurations:")
    print(
        f"  {'PCA':>4} {'Perp':>5} {'MCS':>5} {'MS':>4} {'#Cl':>4} {'Noise%':>7} "
        f"{'WtdD':>6} {'Ent':>5} {'Score':>7} {'Pass':>5}"
    )
    print(f"  {'-' * 60}")
    for _, row, _, _, _ in results[: args.top_configs]:
        print(
            f"  {row['pca_dims']:4} {row['perplexity']:5} {row['min_cluster_size']:5} "
            f"{row['min_samples']:4} {row['n_clusters']:4} {row['noise_pct']:6.1f}% "
            f"{row['weighted_d']:6.2f} {row['entropy_factor']:5.2f} "
            f"{row['composite_score']:7.3f} {'YES' if row['passes_verification'] else 'no':>5}"
        )

    if not results:
        print("\nNo valid configurations found. Exiting.")
        return

    # Step 7: Best config analysis
    print("\n[7/8] Analyzing best configuration...", flush=True)
    best_score, best_row, best_result, best_labels, best_key = results[0]
    best_pca_d, best_perp = best_key
    best_emb = embedding_cache[best_key]
    best_stats = best_result.get("stats", {})

    # KNN propagation
    non_noise_mask = best_labels != -1
    if non_noise_mask.sum() > 0:
        print("  Running KNN label propagation...", flush=True)
        pca_model = pca_model_cache[best_pca_d]
        full_labels = propagate_labels_knn(
            pca_model,
            activations[non_noise_mask],
            best_labels[non_noise_mask],
            activations,
            k=args.knn_k,
        )
        from doxascope.analysis import _compute_transition_rate  # noqa: PLC0415

        transition_rate = _compute_transition_rate(full_labels, metadata)
        print(f"  Transition rate: {transition_rate:.3f}")
    else:
        full_labels = best_labels
        transition_rate = 0.0

    if best_stats:
        ts_corrs = {c: best_stats[c].get("timestep_corr", 0.0) for c in sorted(best_stats.keys())}
        print("  Timestep correlations: " + ", ".join(f"C{c}={r:.3f}" for c, r in ts_corrs.items()))

    # Save labels
    np.save(os.path.join(output_dir, "cluster_labels.npy"), full_labels)
    np.save(os.path.join(output_dir, "best_embedding.npy"), best_emb)

    # Step 8: Generate plots
    print("\n[8/8] Generating plots...", flush=True)

    config_str = f"PCA={best_pca_d}, perp={best_perp}, MCS={best_row['min_cluster_size']}, MS={best_row['min_samples']}"

    tsne_path = os.path.join(output_dir, "tsne_3d_clusters.png")
    plot_3d_clusters(best_emb, best_labels, config_str, tsne_path)

    heatmap_path = os.path.join(output_dir, "cohens_d_heatmap.png")
    if best_stats:
        cluster_ids = sorted(best_stats.keys())
        d_matrix = np.array([best_stats[c]["cohens_d"] for c in cluster_ids])
        cluster_names = [f"C{c} (n={best_stats[c]['size']})" for c in cluster_ids]
        plot_cohens_d_heatmap(d_matrix, feature_names, cluster_names, heatmap_path)

    # Agent lifetime plots
    lifetime_paths = []
    unique_trajectories = np.unique(metadata["trajectory_id"])
    if len(unique_trajectories) > 0:
        rng = np.random.RandomState(args.seed)
        n_agents = min(args.num_agents, len(unique_trajectories))
        selected_trajs = rng.choice(unique_trajectories, size=n_agents, replace=False)

        for traj_id in selected_trajs:
            traj_mask = metadata["trajectory_id"] == traj_id
            traj_features = features[traj_mask]
            traj_timesteps = metadata["timestep"][traj_mask]
            traj_labels = full_labels[traj_mask]

            order = np.argsort(traj_timesteps)
            traj_features = traj_features[order]
            traj_timesteps = traj_timesteps[order]
            traj_labels = traj_labels[order]

            lifetime_path = os.path.join(output_dir, f"trajectory_{traj_id}_lifetime.png")
            plot_agent_lifetime(
                traj_features,
                feature_names,
                traj_timesteps,
                traj_labels,
                traj_id,
                lifetime_path,
            )
            lifetime_paths.append(lifetime_path)

    # Sweep results boxplot
    sweep_plot_path = os.path.join(output_dir, "sweep_scores.png")
    if results:
        import pandas as pd  # noqa: PLC0415

        df = pd.read_csv(csv_path)
        plot_sweep_results(df, sweep_plot_path)

    # Summary stats text
    ts_corr_str = ""
    if best_stats:
        ts_corrs = {c: best_stats[c].get("timestep_corr", 0.0) for c in sorted(best_stats.keys())}
        ts_corr_str = "\nTimestep corr: " + ", ".join(f"C{c}={r:.2f}" for c, r in ts_corrs.items())
    stats_text = (
        f"Best config: {config_str}\n"
        f"Score: {best_score:.4f}\n"
        f"Clusters: {best_row['n_clusters']}, Noise: {best_row['noise_pct']:.1f}%\n"
        f"Weighted |d|: {best_row['weighted_d']:.2f}\n"
        f"Transition rate: {transition_rate:.3f}\n"
        f"Passes verification: {best_row['passes_verification']}"
        f"{ts_corr_str}"
    )

    summary_path = os.path.join(output_dir, "summary.png")
    plot_summary(tsne_path, heatmap_path, stats_text, lifetime_paths, summary_path)

    print(f"\nDone. All outputs in: {output_dir}/")
    print("  summary.png, tsne_3d_clusters.png, cohens_d_heatmap.png")
    print("  sweep_results.csv, cluster_labels.npy")
    if lifetime_paths:
        print(f"  {len(lifetime_paths)} agent lifetime plots")
