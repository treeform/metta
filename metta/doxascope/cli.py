"""Doxascope CLI with argparse subcommands.

Entry point for doxascope analysis tools including behavior mode discovery.

Usage:
    python -m metta.doxascope.cli behavior-modes /path/to/data
"""

import argparse
import sys


def build_parser():
    """Build the top-level argparse parser with subcommands."""
    parser = argparse.ArgumentParser(
        prog="doxascope",
        description="Doxascope analysis tools for metta agent interpretability",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # behavior-modes subcommand
    bm = subparsers.add_parser(
        "behavior-modes",
        help="Discover behavioral modes via PCA -> T-SNE 3D -> HDBSCAN clustering",
        description="Run the full behavior mode discovery pipeline: "
        "PCA dimensionality reduction, T-SNE 3D embedding, "
        "HDBSCAN clustering, Cohen's d effect sizes, and KNN label propagation.",
    )
    bm.add_argument(
        "data_dir",
        type=str,
        help="Path to doxascope JSON directory",
    )
    bm.add_argument(
        "--layer",
        type=str,
        default="memory_vector",
        help="JSON key for the activation vector (default: memory_vector)",
    )
    bm.add_argument(
        "--subsample",
        type=int,
        default=10,
        help="Per-trajectory subsample rate (default: 10)",
    )
    bm.add_argument(
        "--pca-dims",
        type=str,
        default="20,30",
        help="Comma-separated PCA dimensions to sweep (default: 20,30)",
    )
    bm.add_argument(
        "--perplexity",
        type=str,
        default="15,30,50",
        help="Comma-separated T-SNE perplexities to sweep (default: 15,30,50)",
    )
    bm.add_argument(
        "--min-cluster-size",
        type=str,
        default="50,100,200",
        help="Comma-separated HDBSCAN min_cluster_size values (default: 50,100,200)",
    )
    bm.add_argument(
        "--min-samples",
        type=str,
        default="5,10",
        help="Comma-separated HDBSCAN min_samples values (default: 5,10)",
    )
    bm.add_argument(
        "--knn-k",
        type=int,
        default=5,
        help="KNN neighbors for label propagation (default: 5)",
    )
    bm.add_argument(
        "--num-agents",
        type=int,
        default=3,
        help="Number of agents for lifetime visualization (default: 3)",
    )
    bm.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Output directory (default: train_dir/doxascope/results/<data_dir_name>)",
    )
    bm.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed (default: 42)",
    )
    bm.add_argument(
        "--top-configs",
        type=int,
        default=3,
        help="Number of top configurations to display (default: 3)",
    )
    bm.add_argument(
        "--tsne-max-iter",
        type=int,
        default=1000,
        help="T-SNE maximum iterations (default: 1000)",
    )
    bm.add_argument(
        "--n-jobs",
        type=int,
        default=0,
        help="Number of parallel T-SNE workers. 0 = auto (cpu_count/2) (default: 0)",
    )
    bm.add_argument(
        "--no-filter",
        action="store_true",
        default=False,
        help="Disable activation filtering (keep all dims including dead/shared state)",
    )
    bm.add_argument(
        "--max-files",
        type=int,
        default=0,
        help="Limit number of JSON files to load (0 = all). Useful for fast iteration on large datasets.",
    )
    bm.add_argument(
        "--save-all-plots",
        action="store_true",
        default=False,
        help="Save T-SNE and Cohen's d plots for every config in the sweep, not just the best.",
    )

    return parser


def main(argv=None):
    """Main entry point for the doxascope CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    if args.command == "behavior-modes":
        from metta.doxascope.behavior_modes import run_behavior_modes  # noqa: PLC0415

        run_behavior_modes(args)


if __name__ == "__main__":
    main()
