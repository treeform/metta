from __future__ import annotations

import gzip
import os
import struct
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

import torch
from torch.utils.data import Dataset

_MNIST_URL_ROOT = "https://storage.googleapis.com/cvdf-datasets/mnist"
_MNIST_FILES = {
    "train_images": "train-images-idx3-ubyte.gz",
    "train_labels": "train-labels-idx1-ubyte.gz",
    "test_images": "t10k-images-idx3-ubyte.gz",
    "test_labels": "t10k-labels-idx1-ubyte.gz",
}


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


class SequentialMNISTDataset(Dataset):
    """Sequential MNIST with 8-bit pixel tokens in raster order."""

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
    ) -> Tuple["SequentialMNISTDataset", "SequentialMNISTDataset", "SequentialMNISTDataset"]:
        train_images, train_labels, test_images, test_labels = _load_mnist(cache_dir=cache_dir)
        if val_size <= 0:
            raise ValueError("val_size must be positive")
        max_train = int(train_images.shape[0] - val_size)
        if max_train <= 0:
            raise ValueError("Not enough training samples left after reserving validation data")
        train_count = min(int(num_samples), max_train)
        if train_count <= 0:
            raise ValueError("num_samples must be positive")

        gen = torch.Generator().manual_seed(seed)
        perm = torch.randperm(train_images.shape[0], generator=gen)
        train_idx = perm[:train_count]
        val_idx = perm[train_count : train_count + val_size]
        if val_idx.numel() != val_size:
            raise ValueError("Validation split was shorter than requested")

        train = cls(
            train_images.index_select(0, train_idx),
            train_labels.index_select(0, train_idx),
            ids=train_idx.tolist(),
        )
        val = cls(
            train_images.index_select(0, val_idx),
            train_labels.index_select(0, val_idx),
            ids=val_idx.tolist(),
        )
        test_ids = list(range(train_images.shape[0], train_images.shape[0] + test_images.shape[0]))
        test = cls(test_images, test_labels, ids=test_ids)
        return train, val, test


__all__ = ["SequentialMNISTDataset"]
