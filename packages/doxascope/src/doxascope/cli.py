"""CLI entry point for doxascope behavior-mode analysis."""

import argparse


def _add_behavior_modes_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("data_dir", help="Path to directory containing doxascope JSON files")
    parser.add_argument("--layer", default="memory_vector", help="JSON key for activation vector")
    parser.add_argument("--subsample", type=int, default=10, help="Keep every Nth record per agent")
    parser.add_argument("--max-files", type=int, default=0, help="Max JSON files to load (0=all)")
    parser.add_argument("--no-filter", action="store_true", help="Skip activation filtering")

    parser.add_argument(
        "--embedding-method",
        choices=["tsne", "umap"],
        default="tsne",
        help="Embedding method (default: tsne)",
    )
    parser.add_argument("--pca-dims", default="20", help="Comma-separated PCA dimensions to try")
    parser.add_argument("--perplexity", default="30,50", help="Comma-separated T-SNE perplexities")
    parser.add_argument("--tsne-max-iter", type=int, default=1000, help="T-SNE max iterations")
    parser.add_argument("--umap-n-neighbors", type=int, default=30, help="UMAP n_neighbors")
    parser.add_argument("--umap-min-dist", type=float, default=0.1, help="UMAP min_dist")

    parser.add_argument(
        "--min-cluster-size",
        default="200",
        help="Comma-separated HDBSCAN min_cluster_size",
    )
    parser.add_argument(
        "--min-samples",
        default="10",
        help="Comma-separated HDBSCAN min_samples",
    )
    parser.add_argument("--knn-k", type=int, default=5, help="KNN neighbors for label propagation")

    parser.add_argument("--num-agents", type=int, default=5, help="Number of lifetime plots")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Output directory (default: train_dir/doxascope/results/<dir_name>)",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--top-configs", type=int, default=10, help="Number of top configs to show")
    parser.add_argument("--n-jobs", type=int, default=4, help="Parallel workers for T-SNE")
    parser.add_argument("--save-all-plots", action="store_true", help="Save plots for all configs")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Doxascope: behavior-mode discovery from memory vectors",
    )
    subparsers = parser.add_subparsers(dest="command")

    bm_parser = subparsers.add_parser("behavior-modes", help="Run behavior-mode discovery pipeline")
    _add_behavior_modes_args(bm_parser)

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return

    if args.command == "behavior-modes":
        from doxascope.pipeline import run_behavior_modes  # noqa: PLC0415

        run_behavior_modes(args)


if __name__ == "__main__":
    main()
