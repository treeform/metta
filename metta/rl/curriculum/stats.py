"""
Statistics utilities for curriculum components.

Provides StatsCache for caching computed statistics and
BucketAnalyzer for analyzing probability distributions across parameter buckets.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Callable

import numpy as np


def _make_default_dict_int():
    """Factory function for creating defaultdict(int) - needed for pickling."""
    return defaultdict(int)


def _make_deque_maxlen_100():
    """Factory function for creating deque(maxlen=100) - needed for pickling."""
    return deque(maxlen=100)


class StatsCache:
    """Caches computed statistics with optional key-prefixing."""

    def __init__(self):
        self._cache: dict[str, dict[str, float]] = {}
        self._valid = False

    def invalidate(self):
        self._valid = False

    def get(self, compute_fn: Callable[[], dict[str, float]], prefix: str = "") -> dict[str, float]:
        key = prefix or "_default"
        if self._valid and key in self._cache:
            return self._cache[key]
        stats = compute_fn()
        if prefix:
            stats = {f"{prefix}{k}": v for k, v in stats.items()}
        self._cache[key] = stats
        self._valid = True
        return stats


class BucketAnalyzer:
    """Analyzes probability distributions across parameter buckets.

    Tracks task completion patterns across different parameter dimensions
    to understand curriculum coverage and learning patterns. "Bucket" refers
    to cross-sections of the parameter space being analyzed.
    """

    def __init__(self, max_bucket_axes: int = 3, enable_detailed_logging: bool = False):
        self.max_bucket_axes = max_bucket_axes
        self.enable_detailed_logging = enable_detailed_logging

        # Bucket tracking: bucket_name -> task_id -> value
        self._bucket_tracking: dict[str, dict[int, Any]] = defaultdict(dict)

        # Completion counts per bucket bin: bucket_name -> bin_index -> count
        self._bucket_completion_counts: dict[str, dict[int, int]] = defaultdict(_make_default_dict_int)

        # Bucket binning configuration: bucket_name -> bin_edges
        self._bucket_bins: dict[str, list[float]] = {}

        # Track if bucket contains discrete vs continuous values
        self._bucket_is_discrete: dict[str, bool] = {}

        # Recent completion history for density analysis
        self._bucket_completion_history: dict[str, deque] = defaultdict(_make_deque_maxlen_100)

        # Monitored buckets (limited by max_bucket_axes)
        self._monitored_buckets: set = set()

        # Cache for expensive density statistics
        self._density_stats_cache: dict[str, dict[str, float]] | None = None
        self._density_cache_valid = False

    def extract_bucket_values(self, task) -> dict[str, Any]:
        """Extract bucket values from a task's environment configuration."""
        bucket_values = {}

        if hasattr(task, "bucket_values"):
            bucket_values = task.bucket_values

        return bucket_values

    def update_task_completion(self, task_id: int, bucket_values: dict[str, Any], score: float) -> None:
        """Update bucket analysis with task completion data.

        Args:
            task_id: Unique task identifier
            bucket_values: Parameter bucket values for this task (e.g., {"map_size": "large", "num_agents": 4})
            score: Task completion score
        """
        # Store bucket values for this task
        for bucket_name, value in bucket_values.items():
            self._bucket_tracking[bucket_name][task_id] = value

            # Initialize bucket if not seen before
            if bucket_name not in self._bucket_bins:
                self._initialize_bucket_bins(bucket_name, value)

            # Update monitored buckets (limited by max_bucket_axes)
            if len(self._monitored_buckets) < self.max_bucket_axes:
                self._monitored_buckets.add(bucket_name)
            elif bucket_name not in self._monitored_buckets:
                continue  # Skip non-monitored buckets

            # Get bin index and update completion count
            bin_index = self._get_bin_index(bucket_name, value)
            if bin_index is not None:
                self._bucket_completion_counts[bucket_name][bin_index] += 1
                self._bucket_completion_history[bucket_name].append((bin_index, score))

        # Invalidate density cache when completion data changes
        self._density_cache_valid = False

    def get_bucket_distribution_stats(self) -> dict[str, dict[str, float]]:
        """Get probability distribution statistics across parameter buckets."""
        # Return cached result if valid
        if self._density_cache_valid and self._density_stats_cache is not None:
            return self._density_stats_cache

        stats = {}

        # Get sorted bucket names to ensure consistent ordering for "first three buckets"
        sorted_bucket_names = sorted(self._monitored_buckets)

        for bucket_name in sorted_bucket_names:
            if bucket_name not in self._bucket_completion_counts:
                continue

            completion_counts = self._bucket_completion_counts[bucket_name]
            if not completion_counts:
                continue

            # Basic distribution statistics
            total_completions = sum(completion_counts.values())
            num_bins_used = len(completion_counts)
            num_total_bins = len(self._bucket_bins.get(bucket_name, []))

            # Calculate distribution metrics
            coverage = num_bins_used / max(1, num_total_bins)
            mean_completions_per_bin = total_completions / max(1, num_bins_used)

            # Calculate entropy of bucket distribution (higher = more uniform coverage)
            bucket_probs = [count / total_completions for count in completion_counts.values()]
            entropy = -sum(p * np.log(p + 1e-10) for p in bucket_probs if p > 0)

            # Identify underexplored regions
            completion_values = list(completion_counts.values())
            if completion_values:
                distribution_variance = np.var(completion_values)
                underexplored_bins = sum(1 for count in completion_values if count < mean_completions_per_bin * 0.5)
            else:
                distribution_variance = 0.0
                underexplored_bins = 0

            bucket_stats = {
                "total_completions": total_completions,
                "coverage": coverage,
                "mean_completions_per_bin": mean_completions_per_bin,
                "entropy": entropy,
                "distribution_variance": distribution_variance,
                "underexplored_bins": underexplored_bins,
                "num_bins_used": num_bins_used,
                "num_total_bins": num_total_bins,
            }

            # Add individual bucket probabilities if detailed logging is enabled and this is one of the first 3 buckets
            if self.enable_detailed_logging:
                bucket_index = sorted_bucket_names.index(bucket_name)
                if bucket_index < 3 and total_completions > 0:  # First three buckets
                    # Get all possible bins (not just used ones)
                    all_bins = self._bucket_bins.get(bucket_name, [])
                    for bin_idx in range(min(len(all_bins), 20)):  # Limit to first 20 buckets to avoid spam
                        count = completion_counts.get(bin_idx, 0)
                        probability = count / total_completions
                        bucket_stats[f"bucket_{bin_idx}_probability"] = probability
                        bucket_stats[f"bucket_{bin_idx}_count"] = count

                        # Add bin value for context (if available)
                        if bin_idx < len(all_bins):
                            bin_value = all_bins[bin_idx]
                            if isinstance(bin_value, (int, float)):
                                bucket_stats[f"bucket_{bin_idx}_value"] = float(bin_value)
                            else:
                                # For categorical values, we can't log the string directly to wandb
                                # So we'll create a hash or index
                                bucket_stats[f"bucket_{bin_idx}_value_hash"] = hash(str(bin_value)) % 1000000

            stats[bucket_name] = bucket_stats

        # Cache the result
        self._density_stats_cache = stats
        self._density_cache_valid = True
        return stats

    def get_underexplored_regions(self, bucket_name: str) -> list[int]:
        """Get bin indices for underexplored regions in a bucket."""
        if bucket_name not in self._bucket_completion_counts:
            return []

        completion_counts = self._bucket_completion_counts[bucket_name]
        if not completion_counts:
            return []

        mean_completions = sum(completion_counts.values()) / len(completion_counts)
        threshold = mean_completions * 0.3  # Consider bins with <30% of mean as underexplored

        underexplored = []
        for bin_index, count in completion_counts.items():
            if count < threshold:
                underexplored.append(bin_index)

        return underexplored

    def get_base_stats(self) -> dict[str, float]:
        """Get basic bucket analysis statistics."""
        total_tracked_buckets = len(self._monitored_buckets)
        total_tasks_tracked = len(
            set(task_id for bucket_tasks in self._bucket_tracking.values() for task_id in bucket_tasks)
        )

        return {
            "total_tracked_buckets": total_tracked_buckets,
            "total_tasks_tracked": total_tasks_tracked,
            "max_bucket_axes": self.max_bucket_axes,
        }

    def get_detailed_stats(self) -> dict[str, float]:
        """Get detailed bucket distribution statistics (expensive)."""
        if not self.enable_detailed_logging:
            return {}

        # Use cached distribution stats to avoid recomputation
        distribution_stats = self.get_bucket_distribution_stats()
        if distribution_stats:
            avg_coverage = np.mean([stats["coverage"] for stats in distribution_stats.values()])
            avg_entropy = np.mean([stats["entropy"] for stats in distribution_stats.values()])
            avg_completions_per_bin = np.mean(
                [stats["mean_completions_per_bin"] for stats in distribution_stats.values()]
            )
        else:
            avg_coverage = 0.0
            avg_entropy = 0.0
            avg_completions_per_bin = 0.0

        detailed_stats = {
            "avg_bucket_coverage": avg_coverage,
            "avg_bucket_entropy": avg_entropy,
            "avg_completions_per_bin": avg_completions_per_bin,
        }

        # Add individual bucket statistics with proper prefixing
        for bucket_name, bucket_stats in distribution_stats.items():
            for stat_name, stat_value in bucket_stats.items():
                detailed_stats[f"bucket_{bucket_name}_{stat_name}"] = stat_value

        return detailed_stats

    def remove_task(self, task_id: int) -> None:
        """Remove task from bucket tracking."""
        for bucket_tasks in self._bucket_tracking.values():
            bucket_tasks.pop(task_id, None)

        # Invalidate density cache when tasks are removed
        self._density_cache_valid = False

    def _initialize_bucket_bins(self, bucket_name: str, sample_value: Any) -> None:
        """Initialize binning for a new bucket based on sample value."""
        if isinstance(sample_value, (int, float)):
            # Continuous values - create bins
            if isinstance(sample_value, int) and sample_value in range(0, 20):
                # Small integer range - treat as discrete
                self._bucket_bins[bucket_name] = list(range(21))
                self._bucket_is_discrete[bucket_name] = True
            else:
                # Continuous values - create 10 bins around sample
                center = float(sample_value)
                range_size = max(abs(center), 1.0)
                bin_edges = np.linspace(center - range_size, center + range_size, 11)
                self._bucket_bins[bucket_name] = bin_edges.tolist()
                self._bucket_is_discrete[bucket_name] = False
        else:
            # Categorical/string values - treat as discrete
            self._bucket_bins[bucket_name] = [sample_value]
            self._bucket_is_discrete[bucket_name] = True

    def _get_bin_index(self, bucket_name: str, value: Any) -> int | None:
        """Get bin index for a value in the specified bucket."""
        if bucket_name not in self._bucket_bins:
            return None

        bins = self._bucket_bins[bucket_name]

        if self._bucket_is_discrete[bucket_name]:
            # Discrete values - find exact match or add new bin
            if value in bins:
                return bins.index(value)
            else:
                # Add new bin for unseen discrete value
                bins.append(value)
                return len(bins) - 1
        else:
            # Continuous values - find appropriate bin
            bin_edges = np.array(bins)
            bin_index = np.digitize(value, bin_edges) - 1
            # Clamp to valid range
            return max(0, min(bin_index, len(bin_edges) - 2))
