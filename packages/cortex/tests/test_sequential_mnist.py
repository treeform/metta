from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import torch


def _load_sequential_mnist_module():
    module_path = Path(__file__).resolve().parents[1] / "evaluations" / "sequential_mnist.py"
    spec = importlib.util.spec_from_file_location("cortex_evaluation_sequential_mnist", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_sequential_mnist_splits_use_cached_loader(monkeypatch):
    module = _load_sequential_mnist_module()
    train_images = torch.arange(12 * 8, dtype=torch.uint8).view(12, 8)
    train_labels = torch.arange(12, dtype=torch.long) % 10
    test_images = torch.arange(4 * 8, dtype=torch.uint8).view(4, 8)
    test_labels = torch.arange(4, dtype=torch.long) % 10

    monkeypatch.setattr(
        module,
        "_load_mnist",
        lambda cache_dir=None: (train_images, train_labels, test_images, test_labels),
    )

    train, val, test = module.SequentialMNISTDataset.splits(num_samples=6, seed=3, val_size=3)

    assert len(train) == 6
    assert len(val) == 3
    assert len(test) == 4
    seq, label = train[0]
    assert seq.dtype == torch.long
    assert seq.shape == (8,)
    assert label.dtype == torch.long
