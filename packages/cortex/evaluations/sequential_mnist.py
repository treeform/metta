from __future__ import annotations

import gzip
import os
import struct
import urllib.request
from pathlib import Path
from typing import Optional, Sequence, Tuple

import torch
from torch.utils.data import Dataset

_MNIST_URL_ROOT = "https://storage.googleapis.com/cvdf-datasets/mnist"
_MNIST_FILES = {
    "train_images": "train-images-idx3-ubyte.gz",
    "train_labels": "train-labels-idx1-ubyte.gz",
    "test_images": "t10k-images-idx3-ubyte.gz",
    "test_labels": "t10k-labels-idx1-ubyte.gz",
}
_DELAY_TOKEN = 256
_SPLIT_TASKS: tuple[tuple[int, ...], ...] = ((0, 1), (2, 3), (4, 5), (6, 7), (8, 9))


def _cache_root(cache_dir: str | os.PathLike[str] | None = None) -> Path:
    if cache_dir is not None:
        return Path(cache_dir)
    return Path.home() / ".cache" / "metta" / "mnist"


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return
    urllib.request.urlretrieve(url, dest)


def _read_idx_images(path: Path) -> torch.Tensor:
    with gzip.open(path, "rb") as f:
        magic, count, rows, cols = struct.unpack(">IIII", f.read(16))
        if magic != 2051:
            raise ValueError(f"Unexpected image magic number {magic} in {path}")
        payload = f.read()
    images = torch.frombuffer(bytearray(payload), dtype=torch.uint8).clone()
    return images.view(count, rows * cols)


def _read_idx_labels(path: Path) -> torch.Tensor:
    with gzip.open(path, "rb") as f:
        magic, count = struct.unpack(">II", f.read(8))
        if magic != 2049:
            raise ValueError(f"Unexpected label magic number {magic} in {path}")
        payload = f.read()
    labels = torch.frombuffer(bytearray(payload), dtype=torch.uint8).clone()
    if labels.numel() != count:
        raise ValueError(f"Label count mismatch in {path}: header={count} actual={labels.numel()}")
    return labels.to(torch.long)


def _load_mnist(cache_dir: str | os.PathLike[str] | None = None) -> Tuple[torch.Tensor, ...]:
    root = _cache_root(cache_dir)
    root.mkdir(parents=True, exist_ok=True)
    cache_file = root / "mnist_tokenized.pt"
    if cache_file.exists():
        cached = torch.load(cache_file, map_location="cpu")
        return (
            cached["train_images"],
            cached["train_labels"],
            cached["test_images"],
            cached["test_labels"],
        )

    resolved = {}
    for key, filename in _MNIST_FILES.items():
        dest = root / filename
        _download(f"{_MNIST_URL_ROOT}/{filename}", dest)
        resolved[key] = dest

    train_images = _read_idx_images(resolved["train_images"])
    train_labels = _read_idx_labels(resolved["train_labels"])
    test_images = _read_idx_images(resolved["test_images"])
    test_labels = _read_idx_labels(resolved["test_labels"])
    torch.save(
        {
            "train_images": train_images,
            "train_labels": train_labels,
            "test_images": test_images,
            "test_labels": test_labels,
        },
        cache_file,
    )
    return train_images, train_labels, test_images, test_labels


def _filter_by_labels(
    images: torch.Tensor,
    labels: torch.Tensor,
    ids: torch.Tensor,
    allowed_labels: Sequence[int] | None,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    if allowed_labels is None:
        return images, labels, ids
    allowed = torch.tensor(tuple(allowed_labels), dtype=torch.long)
    mask = (labels.unsqueeze(1) == allowed.unsqueeze(0)).any(dim=1)
    return images[mask], labels[mask], ids[mask]


def _build_permutation(permutation_seed: int | None, width: int) -> torch.Tensor | None:
    if permutation_seed is None:
        return None
    gen = torch.Generator().manual_seed(permutation_seed)
    return torch.randperm(width, generator=gen)


def _apply_permutation(images: torch.Tensor, permutation: torch.Tensor | None) -> torch.Tensor:
    if permutation is None:
        return images
    return images.index_select(1, permutation)


def _apply_noise(images: torch.Tensor, *, noise_prob: float, noise_seed: int) -> torch.Tensor:
    if noise_prob <= 0.0:
        return images
    gen = torch.Generator().manual_seed(noise_seed)
    noise_mask = torch.rand(images.shape, generator=gen) < noise_prob
    noise_values = torch.randint(0, 256, images.shape, generator=gen, dtype=torch.int64).to(torch.uint8)
    noisy = images.clone()
    noisy[noise_mask] = noise_values[noise_mask]
    return noisy


def _append_delay_tokens(images: torch.Tensor, *, delay_steps: int, delay_token: int) -> torch.Tensor:
    if delay_steps <= 0:
        return images
    images_long = images.to(torch.long)
    delay = torch.full((images.shape[0], delay_steps), delay_token, dtype=torch.long)
    return torch.cat((images_long, delay), dim=1)


def _materialize_dataset(
    images: torch.Tensor,
    labels: torch.Tensor,
    ids: torch.Tensor,
    *,
    permutation: torch.Tensor | None,
    noise_prob: float,
    noise_seed: int,
    delay_steps: int,
    delay_token: int,
) -> tuple[torch.Tensor, torch.Tensor, list[int]]:
    seqs = _apply_permutation(images, permutation)
    seqs = _apply_noise(seqs, noise_prob=noise_prob, noise_seed=noise_seed)
    seqs = _append_delay_tokens(seqs, delay_steps=delay_steps, delay_token=delay_token)
    return seqs, labels, ids.tolist()


class SequentialMNISTDataset(Dataset):
    """Sequential MNIST with reusable sequence transforms."""

    def __init__(self, seqs: torch.Tensor, labels: torch.Tensor, ids: list[int]) -> None:
        super().__init__()
        self._seqs = seqs
        self._labels = labels
        self.ids = ids

    def __len__(self) -> int:  # type: ignore[override]
        return int(self._seqs.shape[0])

    def __getitem__(self, idx: int):  # type: ignore[override]
        return self._seqs[idx].to(torch.long), self._labels[idx]

    @classmethod
    def splits(
        cls,
        *,
        num_samples: int,
        seed: int = 0,
        val_size: int = 5_000,
        cache_dir: Optional[str] = None,
        permutation_seed: int | None = None,
        noise_prob: float = 0.0,
        delay_steps: int = 0,
        delay_token: int = _DELAY_TOKEN,
        allowed_labels: Sequence[int] | None = None,
    ) -> Tuple["SequentialMNISTDataset", "SequentialMNISTDataset", "SequentialMNISTDataset"]:
        train_images, train_labels, test_images, test_labels = _load_mnist(cache_dir=cache_dir)
        train_ids = torch.arange(train_images.shape[0], dtype=torch.long)
        test_ids = torch.arange(train_images.shape[0], train_images.shape[0] + test_images.shape[0], dtype=torch.long)

        train_images, train_labels, train_ids = _filter_by_labels(train_images, train_labels, train_ids, allowed_labels)
        test_images, test_labels, test_ids = _filter_by_labels(test_images, test_labels, test_ids, allowed_labels)

        if val_size <= 0:
            raise ValueError("val_size must be positive")
        if train_images.shape[0] <= 1:
            raise ValueError("Not enough training samples after filtering")

        available = int(train_images.shape[0])
        train_count = min(int(num_samples), available - 1)
        if train_count <= 0:
            raise ValueError("num_samples must be positive")
        max_val = available - train_count
        val_count = min(int(val_size), max_val)
        if val_count <= 0:
            raise ValueError("Validation split was shorter than requested")

        gen = torch.Generator().manual_seed(seed)
        perm = torch.randperm(available, generator=gen)
        train_idx = perm[:train_count]
        val_idx = perm[train_count : train_count + val_count]
        permutation = _build_permutation(permutation_seed, int(train_images.shape[1]))

        train = cls(
            *_materialize_dataset(
                train_images.index_select(0, train_idx),
                train_labels.index_select(0, train_idx),
                train_ids.index_select(0, train_idx),
                permutation=permutation,
                noise_prob=noise_prob,
                noise_seed=seed,
                delay_steps=delay_steps,
                delay_token=delay_token,
            )
        )
        val = cls(
            *_materialize_dataset(
                train_images.index_select(0, val_idx),
                train_labels.index_select(0, val_idx),
                train_ids.index_select(0, val_idx),
                permutation=permutation,
                noise_prob=noise_prob,
                noise_seed=seed + 1,
                delay_steps=delay_steps,
                delay_token=delay_token,
            )
        )
        test = cls(
            *_materialize_dataset(
                test_images,
                test_labels,
                test_ids,
                permutation=permutation,
                noise_prob=noise_prob,
                noise_seed=seed + 2,
                delay_steps=delay_steps,
                delay_token=delay_token,
            )
        )
        return train, val, test


def split_mnist_task_sequence(
    *,
    num_samples: int,
    seed: int = 0,
    val_size: int = 1_000,
    cache_dir: Optional[str] = None,
    class_tasks: Sequence[Sequence[int]] = _SPLIT_TASKS,
) -> list[tuple[SequentialMNISTDataset, SequentialMNISTDataset, SequentialMNISTDataset]]:
    sequence = []
    for task_index, allowed_labels in enumerate(class_tasks):
        sequence.append(
            SequentialMNISTDataset.splits(
                num_samples=num_samples,
                seed=seed + task_index,
                val_size=val_size,
                cache_dir=cache_dir,
                allowed_labels=allowed_labels,
            )
        )
    return sequence


def permuted_mnist_task_sequence(
    *,
    num_samples: int,
    seed: int = 0,
    num_tasks: int = 5,
    val_size: int = 5_000,
    cache_dir: Optional[str] = None,
) -> list[tuple[SequentialMNISTDataset, SequentialMNISTDataset, SequentialMNISTDataset]]:
    sequence = []
    for task_index in range(num_tasks):
        sequence.append(
            SequentialMNISTDataset.splits(
                num_samples=num_samples,
                seed=seed,
                val_size=val_size,
                cache_dir=cache_dir,
                permutation_seed=seed + 1_000 + task_index,
            )
        )
    return sequence


__all__ = [
    "SequentialMNISTDataset",
    "permuted_mnist_task_sequence",
    "split_mnist_task_sequence",
]
