from __future__ import annotations

import argparse
import logging
import os
import random
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple, cast

import torch
import torch.nn as nn
from cortex.stacks import CortexStack
from cortex.torch_init import enable_determinism, seed_everything
from model import SequenceClassifier  # type: ignore[import-not-found]
from sequential_mnist import (  # type: ignore[import-not-found]
    SequentialMNISTDataset,
    permuted_mnist_task_sequence,
    split_mnist_task_sequence,
)
from stacks import STACKS, StackSpec  # type: ignore[import-not-found]
from synthetic_datasets import (  # type: ignore[import-not-found]
    DelayedRecallDataset,
    DyckDataset,
    MajorityDataset,
    MajorityHeadPadDataset,
)
from torch.utils.data import ConcatDataset, DataLoader, Dataset

# Globals used by optional Axons parity probe
AXONS_PARITY_PROBE: int = 0
EPOCH_IDX: int = 0


def _ensure_disjoint_splits(train_ds, val_ds, test_ds) -> None:
    """Verify train/val/test splits are disjoint by global sample ids.

    All synthetic datasets in this harness expose an `ids` attribute that
    corresponds to the original generation indices. We use sets of these ids
    to assert there is no overlap between splits. If `ids` is missing, we
    log a warning and skip the check.
    """

    def _get_ids(ds):
        return getattr(ds, "ids", None)

    train_ids = _get_ids(train_ds)
    val_ids = _get_ids(val_ds)
    test_ids = _get_ids(test_ds)

    if any(ids is None for ids in (train_ids, val_ids, test_ids)):
        logging.warning("split-disjointness check skipped: `ids` attribute missing on dataset")
        return

    s_tr, s_va, s_te = set(train_ids), set(val_ids), set(test_ids)
    assert s_tr.isdisjoint(s_va), "train/val split leak detected"
    assert s_tr.isdisjoint(s_te), "train/test split leak detected"
    assert s_va.isdisjoint(s_te), "val/test split leak detected"


@dataclass
class TaskSpec:
    name: str
    make_splits: Callable[[], Tuple[torch.utils.data.Dataset, torch.utils.data.Dataset, torch.utils.data.Dataset]]
    vocab_size: int | None
    n_classes: int
    input_dim: int | None = None
    loader_kind: str = "default"
    label_subset: Tuple[int, ...] | None = None


@dataclass
class ContinualTaskSpec:
    name: str
    tasks: List[TaskSpec]
    vocab_size: int | None
    n_classes: int
    input_dim: int | None = None
    loader_kind: str = "default"


class ReplayDataset(Dataset):
    def __init__(self, seqs: torch.Tensor, labels: torch.Tensor, ids: list[int]) -> None:
        super().__init__()
        self._seqs = seqs
        self._labels = labels
        self.ids = ids

    def __len__(self) -> int:  # type: ignore[override]
        return int(self._labels.shape[0])

    def __getitem__(self, idx: int):  # type: ignore[override]
        return self._seqs[idx], self._labels[idx]


#############################################
# Fast TBPTT-breaker datasets (local-only)  #
#############################################


class TwoNeedleXORFast(torch.utils.data.Dataset):
    """Binary parity over head with tail PAD; last-step supervision only.

    - L total steps with final `tail` steps all PAD=0
    - Place exactly two 1s uniformly in the head; with p=0.5, add a third 1
    - Label = parity of ones in head (odd=1, even=0)
    """

    PAD, ONE = 0, 1

    def __init__(
        self,
        num_samples: int,
        *,
        L: int = 256,
        tail: int = 64,
        seed: int = 0,
        start_idx: int = 0,
        end_idx: Optional[int] = None,
    ) -> None:
        super().__init__()
        assert 0 < tail < L
        self.L, self.tail = L, tail
        self.num_samples = num_samples
        self.seed = seed
        seqs, labels = self._generate_all(num_samples, L, tail, seed)
        end_idx = num_samples if end_idx is None else end_idx
        self._seqs = seqs[start_idx:end_idx]
        self._labels = labels[start_idx:end_idx]
        self.ids = list(range(start_idx, end_idx))

    @staticmethod
    def _generate_all(num_samples: int, L: int, tail: int, seed: int) -> Tuple[List[torch.Tensor], torch.Tensor]:
        rng = random.Random(seed)
        head_len = L - tail
        seqs: List[torch.Tensor] = []
        labels: List[int] = []
        for _ in range(num_samples):
            seq = torch.zeros(L, dtype=torch.long)
            i = rng.randrange(head_len)
            j = rng.randrange(head_len)
            while j == i:
                j = rng.randrange(head_len)
            seq[i] = seq[j] = TwoNeedleXORFast.ONE
            ones = 2
            if rng.random() < 0.5:
                k = rng.randrange(head_len)
                while k == i or k == j:
                    k = rng.randrange(head_len)
                seq[k] = TwoNeedleXORFast.ONE
                ones = 3
            label = int(ones % 2 == 1)
            seqs.append(seq)
            labels.append(label)
        return seqs, torch.tensor(labels, dtype=torch.long)

    def __len__(self) -> int:  # type: ignore[override]
        return len(self._seqs)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:  # type: ignore[override]
        return self._seqs[idx], self._labels[idx]

    @classmethod
    def splits(
        cls,
        *,
        num_samples: int,
        L: int = 256,
        tail: int = 64,
        train_frac: float = 0.8,
        val_frac: float = 0.1,
        seed: int = 0,
    ) -> Tuple["TwoNeedleXORFast", "TwoNeedleXORFast", "TwoNeedleXORFast"]:
        n_train = int(num_samples * train_frac)
        n_val = int(num_samples * val_frac)
        assert n_train > 0 and n_val > 0 and (num_samples - n_train - n_val) > 0
        train = cls(num_samples, L=L, tail=tail, seed=seed, start_idx=0, end_idx=n_train)
        val = cls(num_samples, L=L, tail=tail, seed=seed, start_idx=n_train, end_idx=n_train + n_val)
        test = cls(num_samples, L=L, tail=tail, seed=seed, start_idx=n_train + n_val, end_idx=None)
        return train, val, test


class AssocRecallFast(torch.utils.data.Dataset):
    KEY, VAL, QRY, PAD = 0, 1, 2, 3

    def __init__(
        self,
        num_samples: int,
        *,
        L: int = 384,
        K: int = 8,
        tail: int = 128,
        n_key: int = 256,
        n_val: int = 256,
        seed: int = 0,
        start_idx: int = 0,
        end_idx: Optional[int] = None,
    ) -> None:
        super().__init__()
        assert 0 < tail < L
        self.L, self.K, self.tail = L, K, tail
        self.nk, self.nv = n_key, n_val
        self.base = max(n_key, n_val)
        self.num_samples = num_samples
        self.seed = seed
        seqs, labels = self._generate_all(num_samples, L, K, tail, n_key, n_val, seed)
        end_idx = num_samples if end_idx is None else end_idx
        self._seqs = seqs[start_idx:end_idx]
        self._labels = labels[start_idx:end_idx]
        self.ids = list(range(start_idx, end_idx))

    @classmethod
    def _generate_all(
        cls,
        num_samples: int,
        L: int,
        K: int,
        tail: int,
        n_key: int,
        n_val: int,
        seed: int,
    ) -> Tuple[List[torch.Tensor], torch.Tensor]:
        rng = random.Random(seed)
        base = max(n_key, n_val)
        PAD_TOKEN = cls.PAD * base + 0
        head_len = L - tail
        seqs: List[torch.Tensor] = []
        labels: List[int] = []
        for _ in range(num_samples):
            seq = [PAD_TOKEN] * L
            pos = rng.sample(range(head_len), 2 * K)
            keys = [rng.randrange(n_key) for _ in range(K)]
            vals = [rng.randrange(n_val) for _ in range(K)]
            # place keys
            for p, k in zip(pos[:K], keys, strict=False):
                seq[p] = cls.KEY * base + k
            # place values, avoiding collisions by linear probe within head
            for p, v in zip(pos[K:], vals, strict=False):
                q = p
                while seq[q] != PAD_TOKEN:
                    q = (q + 1) % head_len
                seq[q] = cls.VAL * base + v
            j = rng.randrange(K)
            seq[-1] = cls.QRY * base + keys[j]
            seqs.append(torch.tensor(seq, dtype=torch.long))
            labels.append(vals[j])
        return seqs, torch.tensor(labels, dtype=torch.long)

    def __len__(self) -> int:  # type: ignore[override]
        return len(self._seqs)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:  # type: ignore[override]
        return self._seqs[idx], self._labels[idx]

    @classmethod
    def splits(
        cls,
        *,
        num_samples: int,
        L: int = 384,
        K: int = 8,
        tail: int = 128,
        n_key: int = 256,
        n_val: int = 256,
        train_frac: float = 0.8,
        val_frac: float = 0.1,
        seed: int = 0,
    ) -> Tuple["AssocRecallFast", "AssocRecallFast", "AssocRecallFast"]:
        n_train = int(num_samples * train_frac)
        n_val = int(num_samples * val_frac)
        assert n_train > 0 and n_val > 0 and (num_samples - n_train - n_val) > 0
        train = cls(
            num_samples,
            L=L,
            K=K,
            tail=tail,
            n_key=n_key,
            n_val=n_val,
            seed=seed,
            start_idx=0,
            end_idx=n_train,
        )
        val = cls(
            num_samples,
            L=L,
            K=K,
            tail=tail,
            n_key=n_key,
            n_val=n_val,
            seed=seed,
            start_idx=n_train,
            end_idx=n_train + n_val,
        )
        test = cls(
            num_samples,
            L=L,
            K=K,
            tail=tail,
            n_key=n_key,
            n_val=n_val,
            seed=seed,
            start_idx=n_train + n_val,
            end_idx=None,
        )
        return train, val, test


def make_task(task: str, *, num_samples: int, seed: int) -> TaskSpec | ContinualTaskSpec:
    if task == "delayed_recall":
        delay = 512

        def _splits():
            return DelayedRecallDataset.splits(num_samples=num_samples, delay=delay, seed=seed)

        return TaskSpec(name=task, make_splits=_splits, vocab_size=3, n_classes=2)

    if task == "majority":
        length = 1024

        def _splits():
            return MajorityDataset.splits(num_samples=num_samples, length=length, seed=seed)

        return TaskSpec(name=task, make_splits=_splits, vocab_size=3, n_classes=2)

    if task == "majority_headpad":
        length = 1024
        tail_pad_len = 256  # choose chunk-size=256 to make last chunk all PAD

        def _splits():
            return MajorityHeadPadDataset.splits(
                num_samples=num_samples, length=length, tail_pad_len=tail_pad_len, seed=seed
            )

        return TaskSpec(name=task, make_splits=_splits, vocab_size=3, n_classes=2)

    if task == "dyck":
        n_pairs = 50

        def _splits():
            return DyckDataset.splits(num_samples=num_samples, n_pairs=n_pairs, seed=seed)

        return TaskSpec(name=task, make_splits=_splits, vocab_size=2, n_classes=2)

    if task == "two_needle_xor_fast":
        L = 256
        tail = 64

        def _splits():
            return TwoNeedleXORFast.splits(num_samples=num_samples, L=L, tail=tail, seed=seed)

        return TaskSpec(name=task, make_splits=_splits, vocab_size=2, n_classes=2)

    if task == "assoc_recall_fast":
        L = 384
        K = 8
        tail = 128
        n_key = 256
        n_val = 256

        def _splits():
            return AssocRecallFast.splits(
                num_samples=num_samples, L=L, K=K, tail=tail, n_key=n_key, n_val=n_val, seed=seed
            )

        vocab_size = 4 * max(n_key, n_val)
        n_classes = n_val
        return TaskSpec(name=task, make_splits=_splits, vocab_size=vocab_size, n_classes=n_classes)

    if task == "sequential_mnist":
        train_samples = min(num_samples, 55_000)

        def _splits():
            return SequentialMNISTDataset.splits(num_samples=train_samples, seed=seed)

        return TaskSpec(name=task, make_splits=_splits, vocab_size=256, n_classes=10, loader_kind="mnist")

    if task == "permuted_sequential_mnist":
        train_samples = min(num_samples, 55_000)

        def _splits():
            return SequentialMNISTDataset.splits(
                num_samples=train_samples,
                seed=seed,
                permutation_seed=seed + 1_000,
            )

        return TaskSpec(name=task, make_splits=_splits, vocab_size=256, n_classes=10, loader_kind="mnist")

    if task == "noisy_sequential_mnist":
        train_samples = min(num_samples, 55_000)

        def _splits():
            return SequentialMNISTDataset.splits(
                num_samples=train_samples,
                seed=seed,
                noise_prob=0.15,
            )

        return TaskSpec(name=task, make_splits=_splits, vocab_size=256, n_classes=10, loader_kind="mnist")

    if task == "delayed_sequential_mnist":
        train_samples = min(num_samples, 55_000)

        def _splits():
            return SequentialMNISTDataset.splits(
                num_samples=train_samples,
                seed=seed,
                delay_steps=256,
            )

        return TaskSpec(name=task, make_splits=_splits, vocab_size=257, n_classes=10, loader_kind="mnist")

    if task == "split_mnist":
        task_splits = split_mnist_task_sequence(num_samples=min(num_samples, 10_000), seed=seed, val_size=1_000)
        tasks = [
            TaskSpec(
                name=f"{task}_task_{task_index}",
                make_splits=lambda splits=splits: splits,
                vocab_size=256,
                n_classes=10,
                loader_kind="mnist",
                label_subset=tuple(task_labels),
            )
            for task_index, (splits, task_labels) in enumerate(
                zip(task_splits, ((0, 1), (2, 3), (4, 5), (6, 7), (8, 9)), strict=False)
            )
        ]
        return ContinualTaskSpec(name=task, tasks=tasks, vocab_size=256, n_classes=10, loader_kind="mnist")

    if task == "permuted_mnist_sequence":
        task_splits = permuted_mnist_task_sequence(num_samples=min(num_samples, 10_000), seed=seed, num_tasks=5)
        tasks = [
            TaskSpec(
                name=f"{task}_task_{task_index}",
                make_splits=lambda splits=splits: splits,
                vocab_size=256,
                n_classes=10,
                loader_kind="mnist",
            )
            for task_index, splits in enumerate(task_splits)
        ]
        return ContinualTaskSpec(name=task, tasks=tasks, vocab_size=256, n_classes=10, loader_kind="mnist")

    raise ValueError(f"Unknown task: {task}")


def _make_loader_kwargs(task: TaskSpec | ContinualTaskSpec, device: torch.device) -> dict[str, object]:
    if task.loader_kind != "mnist":
        return {}
    num_workers = min(4, os.cpu_count() or 1)
    loader_kwargs: dict[str, object] = {
        "pin_memory": device.type == "cuda",
        "num_workers": num_workers,
        "persistent_workers": num_workers > 0,
    }
    if num_workers > 0:
        loader_kwargs["prefetch_factor"] = 4
    return loader_kwargs


def _build_loaders(
    *,
    task: TaskSpec,
    batch_size: int,
    device: torch.device,
) -> tuple[DataLoader, DataLoader, DataLoader]:
    train_ds, val_ds, test_ds = task.make_splits()
    _ensure_disjoint_splits(train_ds, val_ds, test_ds)
    train_loader = _build_loader(task=task, dataset=train_ds, batch_size=batch_size, device=device, shuffle=True)
    val_loader = _build_loader(task=task, dataset=val_ds, batch_size=batch_size, device=device, shuffle=False)
    test_loader = _build_loader(task=task, dataset=test_ds, batch_size=batch_size, device=device, shuffle=False)
    return train_loader, val_loader, test_loader


def _build_loader(
    *,
    task: TaskSpec | ContinualTaskSpec,
    dataset: Dataset,
    batch_size: int,
    device: torch.device,
    shuffle: bool,
) -> DataLoader:
    generator = torch.Generator().manual_seed(torch.initial_seed()) if shuffle else None
    loader_kwargs = _make_loader_kwargs(task, device)
    return DataLoader(dataset, batch_size=batch_size, shuffle=shuffle, generator=generator, **loader_kwargs)


def _sample_replay_dataset(
    *,
    dataset: Dataset,
    max_samples: int,
    seed: int,
    replay_task_index: int,
) -> ReplayDataset | None:
    if max_samples <= 0 or len(dataset) == 0:
        return None
    count = min(int(max_samples), len(dataset))
    generator = torch.Generator().manual_seed(seed)
    indices = torch.randperm(len(dataset), generator=generator)[:count].tolist()
    seqs = []
    labels = []
    ids = []
    dataset_ids = getattr(dataset, "ids", None)
    for offset, idx in enumerate(indices):
        seq, label = dataset[idx]
        seqs.append(seq.clone() if torch.is_tensor(seq) else torch.as_tensor(seq))
        labels.append(int(label))
        if dataset_ids is None:
            ids.append(replay_task_index * 1_000_000 + offset)
        else:
            ids.append(replay_task_index * 1_000_000 + int(dataset_ids[idx]))
    return ReplayDataset(torch.stack(seqs), torch.tensor(labels, dtype=torch.long), ids=ids)


def _build_model(
    *,
    stack: CortexStack,
    d_hidden: int,
    vocab_size: int | None,
    n_classes: int,
    input_dim: int | None,
    device: torch.device,
) -> SequenceClassifier:
    model = SequenceClassifier(
        stack=stack,
        vocab_size=vocab_size,
        d_hidden=d_hidden,
        n_classes=n_classes,
        input_dim=input_dim,
    )
    model.to(device)
    total_params = sum(p.numel() for p in model.parameters())
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    logging.info("model parameters: total=%d trainable=%d", total_params, trainable_params)
    return model


def _build_optimizer(
    *,
    model: SequenceClassifier,
    stack: CortexStack,
    lr: float,
    weight_decay: float | None,
    axon_lr_mult: float,
    axon_weight_decay: float | None,
) -> torch.optim.Optimizer:
    if axon_lr_mult != 1.0 or axon_weight_decay is not None:
        axon_names = (
            "nu_log",
            "theta_log",
            "w1",
            "w2",
            "nu_log_base",
            "nu_log_delta",
            "theta_log_base",
            "theta_log_delta",
            "w1_base",
            "w1_delta",
            "w2_base",
            "w2_delta",
        )
        axon_params = []
        base_params = []
        for name, param in model.named_parameters():
            if any(name.endswith(key) or (f".{key}" in name) for key in axon_names):
                axon_params.append(param)
            else:
                base_params.append(param)
        base_group: dict[str, object] = {"params": base_params, "lr": lr}
        if weight_decay is not None:
            base_group["weight_decay"] = float(weight_decay)
        param_groups = [
            base_group,
            {
                "params": axon_params,
                "lr": lr * max(axon_lr_mult, 0.0),
                **({"weight_decay": float(axon_weight_decay)} if axon_weight_decay is not None else {}),
            },
        ]
        logging.info(
            "optimizer param groups: base=%d axon=%d (lr_mult=%.2f, wd=%s)",
            sum(param.numel() for param in base_params),
            sum(param.numel() for param in axon_params),
            axon_lr_mult,
            "None" if axon_weight_decay is None else f"{axon_weight_decay}",
        )
        return torch.optim.AdamW(param_groups)
    tissue_weight_decay = 0.0 if getattr(stack, "spec", None) is not None else None
    effective_weight_decay = tissue_weight_decay if weight_decay is None else float(weight_decay)
    opt_kwargs: dict[str, float] = {"lr": lr}
    if effective_weight_decay is not None:
        opt_kwargs["weight_decay"] = effective_weight_decay
    return torch.optim.AdamW(model.parameters(), **opt_kwargs)


def _zero_rtu_traces_in_state(state) -> tuple[int, int]:
    if state is None or not hasattr(state, "keys"):
        return (0, 0)

    trace_keys = (
        "E_nu_c1",
        "E_nu_c2",
        "E_th_c1",
        "E_th_c2",
        "E_w1_c1",
        "E_w1_c2",
        "E_w2_c1",
        "E_w2_c2",
    )

    scanned = 0
    zeroed = 0

    def _recurse(td, path: str) -> None:
        nonlocal scanned, zeroed
        if td is None or not hasattr(td, "keys"):
            return
        td_keys = list(td.keys())
        has_explicit_traces = any(key in td_keys for key in trace_keys)
        looks_like_axon_state = ("hc1" in td_keys) and ("hc2" in td_keys)
        if has_explicit_traces or looks_like_axon_state:
            scanned += 1
            pre_stats = []
            for name in td_keys:
                if (name in trace_keys or name.startswith("E_")) and torch.is_tensor(td.get(name)):
                    tensor = td.get(name)
                    pre_stats.append((name, float(tensor.norm().item())))
            if pre_stats:
                msg = ", ".join(f"{name}:l2={value:.3e}" for name, value in pre_stats)
                logging.debug("[traces] before-zero path=%s %s", path, msg)
            for name in list(td_keys):
                if (name in trace_keys or name.startswith("E_")) and torch.is_tensor(td.get(name)):
                    with torch.no_grad():
                        tensor = td.get(name)
                        td[name] = torch.zeros_like(tensor)
            zeroed += 1
            post_nonzero = []
            for name in td_keys:
                if (name in trace_keys or name.startswith("E_")) and torch.is_tensor(td.get(name)):
                    tensor = td.get(name)
                    if float(tensor.abs().sum().item()) != 0.0:
                        post_nonzero.append(name)
            if post_nonzero:
                logging.warning("[traces] non-zero after zeroing path=%s keys=%s", path, post_nonzero)
            else:
                logging.debug("[traces] after-zero path=%s all-zero", path)

        for key in td_keys:
            child = td.get(key)
            if hasattr(child, "keys"):
                _recurse(child, f"{path}/{key}")

    for key in list(state.keys()):
        sub = state.get(key)
        if hasattr(sub, "keys"):
            _recurse(sub, key)
    logging.debug("[traces] summary: scanned=%d zeroed=%d", scanned, zeroed)
    return scanned, zeroed


def _run_epoch(
    *,
    model: SequenceClassifier,
    loader: DataLoader,
    train: bool,
    device: torch.device,
    criterion: nn.Module,
    opt: torch.optim.Optimizer | None,
    chunk_size: int | None,
    rtu_disable_traces_last_chunk: bool,
    reset_state_before_last_chunk: bool,
) -> Tuple[float, float]:
    model.train(train)
    total_loss = 0.0
    correct = 0
    total = 0
    warned_no_traces = False
    chunk_enabled = bool(chunk_size and chunk_size > 0)

    for seq, labels in loader:
        state = None
        seq = seq.to(device, non_blocking=device.type == "cuda")
        labels = labels.to(device, non_blocking=device.type == "cuda")
        if train:
            assert opt is not None
            opt.zero_grad(set_to_none=True)
        if chunk_enabled:
            time_steps = seq.size(1)
            current_chunk = int(cast(int, chunk_size))
            assert current_chunk > 0
            logits = None
            n_full = time_steps // current_chunk
            tail = time_steps % current_chunk
            if n_full > 0:
                last_full_to_process = n_full if tail > 0 else max(n_full - 1, 0)
                for chunk_idx in range(last_full_to_process):
                    start = chunk_idx * current_chunk
                    end = start + current_chunk
                    with torch.no_grad():
                        _, state = model(seq[:, start:end], state)
                        if state is not None:
                            state = state.detach()
            if rtu_disable_traces_last_chunk and state is not None:
                scanned, zeroed = _zero_rtu_traces_in_state(state)
                if scanned == 0 and not warned_no_traces:
                    warned_no_traces = True
                    logging.warning(
                        "rtu-disable-traces-last-chunk requested, but no Axon/RTU traces were found in state. "
                        "This flag is a no-op for stacks without AxonCore/AxonLayer (e.g., slstm_postup)."
                    )
                del zeroed
            if reset_state_before_last_chunk:
                state = None
            if tail > 0:
                start = n_full * current_chunk
                logits, state = model(seq[:, start:], state)
            else:
                start = (n_full - 1) * current_chunk if n_full > 0 else 0
                logits, state = model(seq[:, start : start + current_chunk], state)
        else:
            logits, state = model(seq, state)
        loss = criterion(logits, labels)
        if (
            train
            and opt is not None
            and AXONS_PARITY_PROBE > 0
            and hasattr(model, "stack")
            and hasattr(model.stack, "scaffolds")
            and len(model.stack.scaffolds) > 0
            and hasattr(model.stack.scaffolds[0], "core")
            and model.stack.scaffolds[0].core.__class__.__name__ == "AxonCore"
            and total == 0
            and (EPOCH_IDX % max(AXONS_PARITY_PROBE, 1) == 0)
        ):
            import copy  # noqa: PLC0415

            model_a = copy.deepcopy(model).to(device)
            model_b = copy.deepcopy(model).to(device)
            os.environ["CORTEX_DISABLE_TRITON"] = "1"
            opt_a = torch.optim.SGD(model_a.parameters(), lr=0.0)
            opt_a.zero_grad(set_to_none=True)
            logits_a, _ = model_a(seq, state=None)
            loss_a = criterion(logits_a, labels)
            loss_a.backward()
            grads_a = [p.grad.detach().flatten() for p in model_a.parameters() if p.grad is not None]

            os.environ.pop("CORTEX_DISABLE_TRITON", None)
            opt_b = torch.optim.SGD(model_b.parameters(), lr=0.0)
            opt_b.zero_grad(set_to_none=True)
            logits_b, _ = model_b(seq, state=None)
            loss_b = criterion(logits_b, labels)
            loss_b.backward()
            grads_b = [p.grad.detach().flatten() for p in model_b.parameters() if p.grad is not None]

            if len(grads_a) == len(grads_b):
                diffs = [torch.max(torch.abs(a - b)).item() for a, b in zip(grads_a, grads_b, strict=False)]
                max_diff = max(diffs) if diffs else 0.0
                logging.info(
                    "[parity] max_grad_diff=%.3e (loss_pt=%.6f loss_tr=%.6f)",
                    max_diff,
                    loss_a.item(),
                    loss_b.item(),
                )
            else:
                logging.info("[parity] grad list length mismatch: %d vs %d", len(grads_a), len(grads_b))
        if train:
            assert opt is not None
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            opt.step()
        total_loss += loss.item() * seq.size(0)
        preds = logits.argmax(dim=-1)
        correct += (preds == labels).sum().item()
        total += seq.size(0)

    avg_loss = total_loss / max(total, 1)
    acc = correct / max(total, 1)
    return avg_loss, acc


def _compute_avg_forgetting(task_test_history: list[list[float]]) -> float:
    if not task_test_history:
        return 0.0
    n_tasks = len(task_test_history[-1])
    if n_tasks <= 1:
        return 0.0
    final_scores = task_test_history[-1]
    forgetting = []
    for task_index in range(n_tasks - 1):
        best_seen = max(stage_scores[task_index] for stage_scores in task_test_history[task_index:])
        forgetting.append(best_seen - final_scores[task_index])
    return sum(forgetting) / len(forgetting)


def _compute_backward_transfer(task_test_history: list[list[float]]) -> float:
    if not task_test_history:
        return 0.0
    n_tasks = len(task_test_history[-1])
    if n_tasks <= 1:
        return 0.0
    deltas = []
    for task_index in range(n_tasks - 1):
        baseline = task_test_history[task_index][task_index]
        final_score = task_test_history[-1][task_index]
        deltas.append(final_score - baseline)
    return sum(deltas) / len(deltas)


def _evaluate_masked_accuracy(
    *,
    model: SequenceClassifier,
    loader: DataLoader,
    device: torch.device,
    allowed_labels: Tuple[int, ...],
) -> float:
    model.eval()
    allowed = torch.tensor(allowed_labels, device=device, dtype=torch.long)
    correct = 0
    total = 0
    with torch.no_grad():
        for seq, labels in loader:
            seq = seq.to(device, non_blocking=device.type == "cuda")
            labels = labels.to(device, non_blocking=device.type == "cuda")
            logits, _ = model(seq, state=None)
            masked_logits = logits.index_select(dim=-1, index=allowed)
            preds = allowed[masked_logits.argmax(dim=-1)]
            correct += (preds == labels).sum().item()
            total += seq.size(0)
    return correct / max(total, 1)


def train_one(
    *,
    stack: CortexStack,
    d_hidden: int,
    task: TaskSpec,
    device: torch.device,
    epochs: int,
    batch_size: int,
    lr: float,
    weight_decay: float | None = None,
    axon_lr_mult: float = 1.0,
    axon_weight_decay: float | None = None,
    chunk_size: int | None = None,
    rtu_disable_traces_last_chunk: bool = False,
    reset_state_before_last_chunk: bool = False,
    axons_parity_probe: int = 0,
) -> Dict[str, float]:
    train_loader, val_loader, test_loader = _build_loaders(task=task, batch_size=batch_size, device=device)
    model = _build_model(
        stack=stack,
        d_hidden=d_hidden,
        vocab_size=task.vocab_size,
        n_classes=task.n_classes,
        input_dim=task.input_dim,
        device=device,
    )
    opt = _build_optimizer(
        model=model,
        stack=stack,
        lr=lr,
        weight_decay=weight_decay,
        axon_lr_mult=axon_lr_mult,
        axon_weight_decay=axon_weight_decay,
    )
    criterion = nn.CrossEntropyLoss()
    if chunk_size and chunk_size > 0:
        logging.info("chunked processing enabled: chunk_size=%d", int(chunk_size))

    best_val = 0.0
    global AXONS_PARITY_PROBE, EPOCH_IDX
    env_probe = int(os.getenv("AXONS_PARITY_PROBE", "0"))
    AXONS_PARITY_PROBE = axons_parity_probe if axons_parity_probe > 0 else env_probe
    EPOCH_IDX = 0

    for epoch in range(1, epochs + 1):
        EPOCH_IDX = epoch
        train_loss, train_acc = _run_epoch(
            model=model,
            loader=train_loader,
            train=True,
            device=device,
            criterion=criterion,
            opt=opt,
            chunk_size=chunk_size,
            rtu_disable_traces_last_chunk=rtu_disable_traces_last_chunk,
            reset_state_before_last_chunk=reset_state_before_last_chunk,
        )
        val_loss, val_acc = _run_epoch(
            model=model,
            loader=val_loader,
            train=False,
            device=device,
            criterion=criterion,
            opt=None,
            chunk_size=chunk_size,
            rtu_disable_traces_last_chunk=rtu_disable_traces_last_chunk,
            reset_state_before_last_chunk=reset_state_before_last_chunk,
        )
        best_val = max(best_val, val_acc)
        current_lr = opt.param_groups[0].get("lr", float("nan"))
        logging.info(
            "epoch=%d lr=%.6f train_loss=%.4f train_acc=%.4f val_loss=%.4f val_acc=%.4f",
            epoch,
            current_lr,
            train_loss,
            train_acc,
            val_loss,
            val_acc,
        )

    test_loss, test_acc = _run_epoch(
        model=model,
        loader=test_loader,
        train=False,
        device=device,
        criterion=criterion,
        opt=None,
        chunk_size=chunk_size,
        rtu_disable_traces_last_chunk=rtu_disable_traces_last_chunk,
        reset_state_before_last_chunk=reset_state_before_last_chunk,
    )
    return {"val_acc": best_val, "test_acc": test_acc, "test_loss": test_loss}


def train_continual(
    *,
    stack: CortexStack,
    d_hidden: int,
    task: ContinualTaskSpec,
    device: torch.device,
    epochs: int,
    batch_size: int,
    lr: float,
    weight_decay: float | None = None,
    axon_lr_mult: float = 1.0,
    axon_weight_decay: float | None = None,
    chunk_size: int | None = None,
    rtu_disable_traces_last_chunk: bool = False,
    reset_state_before_last_chunk: bool = False,
    axons_parity_probe: int = 0,
    replay_examples_per_task: int = 0,
) -> Dict[str, float]:
    if not task.tasks:
        raise ValueError("Continual task sequence is empty")
    if chunk_size and chunk_size > 0:
        logging.info("chunked processing enabled: chunk_size=%d", int(chunk_size))
    task_splits = [task_spec.make_splits() for task_spec in task.tasks]
    for train_ds, val_ds, test_ds in task_splits:
        _ensure_disjoint_splits(train_ds, val_ds, test_ds)
    model = _build_model(
        stack=stack,
        d_hidden=d_hidden,
        vocab_size=task.vocab_size,
        n_classes=task.n_classes,
        input_dim=task.input_dim,
        device=device,
    )
    opt = _build_optimizer(
        model=model,
        stack=stack,
        lr=lr,
        weight_decay=weight_decay,
        axon_lr_mult=axon_lr_mult,
        axon_weight_decay=axon_weight_decay,
    )
    criterion = nn.CrossEntropyLoss()

    global AXONS_PARITY_PROBE, EPOCH_IDX
    env_probe = int(os.getenv("AXONS_PARITY_PROBE", "0"))
    AXONS_PARITY_PROBE = axons_parity_probe if axons_parity_probe > 0 else env_probe
    EPOCH_IDX = 0

    test_history: list[list[float]] = []
    task_inc_test_history: list[list[float]] = []
    final_vals: list[float] = []
    final_tests: list[float] = []
    final_test_losses: list[float] = []
    final_task_inc_tests: list[float] = []
    replay_datasets: list[ReplayDataset] = []

    for task_index, (task_spec, task_split) in enumerate(zip(task.tasks, task_splits, strict=False), start=1):
        train_ds, val_ds, _ = task_split
        target_train_size = len(train_ds)
        if replay_datasets:
            replay_budget = min(sum(len(ds) for ds in replay_datasets), max(target_train_size - 1, 0))
            current_budget = max(target_train_size - replay_budget, 1)
            sampled_current = _sample_replay_dataset(
                dataset=train_ds,
                max_samples=current_budget,
                seed=1_000 + task_index,
                replay_task_index=0,
            )
            assert sampled_current is not None
            replay_pool = ConcatDataset(replay_datasets)
            sampled_replay = _sample_replay_dataset(
                dataset=replay_pool,
                max_samples=replay_budget,
                seed=2_000 + task_index,
                replay_task_index=task_index,
            )
            replay_parts: list[Dataset] = [sampled_current]
            if sampled_replay is not None:
                replay_parts.append(sampled_replay)
            train_ds = replay_parts[0] if len(replay_parts) == 1 else ConcatDataset(replay_parts)
            logging.info(
                "task=%s replay_examples=%d replay_tasks=%d current_examples=%d",
                task_spec.name,
                replay_budget,
                len(replay_datasets),
                current_budget,
            )
        train_loader = _build_loader(
            task=task_spec,
            dataset=train_ds,
            batch_size=batch_size,
            device=device,
            shuffle=True,
        )
        val_loader = _build_loader(
            task=task_spec,
            dataset=val_ds,
            batch_size=batch_size,
            device=device,
            shuffle=False,
        )
        logging.info("starting continual task=%s (%d/%d)", task_spec.name, task_index, len(task.tasks))
        for epoch in range(1, epochs + 1):
            EPOCH_IDX = epoch
            train_loss, train_acc = _run_epoch(
                model=model,
                loader=train_loader,
                train=True,
                device=device,
                criterion=criterion,
                opt=opt,
                chunk_size=chunk_size,
                rtu_disable_traces_last_chunk=rtu_disable_traces_last_chunk,
                reset_state_before_last_chunk=reset_state_before_last_chunk,
            )
            val_loss, val_acc = _run_epoch(
                model=model,
                loader=val_loader,
                train=False,
                device=device,
                criterion=criterion,
                opt=None,
                chunk_size=chunk_size,
                rtu_disable_traces_last_chunk=rtu_disable_traces_last_chunk,
                reset_state_before_last_chunk=reset_state_before_last_chunk,
            )
            current_lr = opt.param_groups[0].get("lr", float("nan"))
            logging.info(
                "task=%s epoch=%d lr=%.6f train_loss=%.4f train_acc=%.4f val_loss=%.4f val_acc=%.4f",
                task_spec.name,
                epoch,
                current_lr,
                train_loss,
                train_acc,
                val_loss,
                val_acc,
            )

        seen_vals: list[float] = []
        seen_tests: list[float] = []
        seen_test_losses: list[float] = []
        seen_task_inc_tests: list[float] = []
        for seen_task, (_, seen_val_ds, seen_test_ds) in zip(
            task.tasks[:task_index],
            task_splits[:task_index],
            strict=False,
        ):
            seen_val_loader = _build_loader(
                task=seen_task,
                dataset=seen_val_ds,
                batch_size=batch_size,
                device=device,
                shuffle=False,
            )
            seen_test_loader = _build_loader(
                task=seen_task,
                dataset=seen_test_ds,
                batch_size=batch_size,
                device=device,
                shuffle=False,
            )
            _, seen_val_acc = _run_epoch(
                model=model,
                loader=seen_val_loader,
                train=False,
                device=device,
                criterion=criterion,
                opt=None,
                chunk_size=chunk_size,
                rtu_disable_traces_last_chunk=rtu_disable_traces_last_chunk,
                reset_state_before_last_chunk=reset_state_before_last_chunk,
            )
            seen_test_loss, seen_test_acc = _run_epoch(
                model=model,
                loader=seen_test_loader,
                train=False,
                device=device,
                criterion=criterion,
                opt=None,
                chunk_size=chunk_size,
                rtu_disable_traces_last_chunk=rtu_disable_traces_last_chunk,
                reset_state_before_last_chunk=reset_state_before_last_chunk,
            )
            logging.info(
                "after task=%s eval_task=%s val_acc=%.4f test_acc=%.4f test_loss=%.4f",
                task_spec.name,
                seen_task.name,
                seen_val_acc,
                seen_test_acc,
                seen_test_loss,
            )
            seen_vals.append(seen_val_acc)
            seen_tests.append(seen_test_acc)
            seen_test_losses.append(seen_test_loss)
            if seen_task.label_subset is not None:
                task_inc_test_acc = _evaluate_masked_accuracy(
                    model=model,
                    loader=seen_test_loader,
                    device=device,
                    allowed_labels=seen_task.label_subset,
                )
                logging.info(
                    "after task=%s eval_task=%s task_test_acc=%.4f labels=%s",
                    task_spec.name,
                    seen_task.name,
                    task_inc_test_acc,
                    seen_task.label_subset,
                )
                seen_task_inc_tests.append(task_inc_test_acc)
        test_history.append(seen_tests)
        if seen_task_inc_tests:
            task_inc_test_history.append(seen_task_inc_tests)
        final_vals = seen_vals
        final_tests = seen_tests
        final_test_losses = seen_test_losses
        final_task_inc_tests = seen_task_inc_tests
        replay_ds = _sample_replay_dataset(
            dataset=task_split[0],
            max_samples=replay_examples_per_task,
            seed=1337 + task_index,
            replay_task_index=task_index,
        )
        if replay_ds is not None:
            replay_datasets.append(replay_ds)

    metrics = {
        "val_acc": sum(final_vals) / len(final_vals),
        "test_acc": sum(final_tests) / len(final_tests),
        "test_loss": sum(final_test_losses) / len(final_test_losses),
        "avg_forgetting": _compute_avg_forgetting(test_history),
        "backward_transfer": _compute_backward_transfer(test_history),
    }
    if final_task_inc_tests:
        metrics["task_test_acc"] = sum(final_task_inc_tests) / len(final_task_inc_tests)
        metrics["task_avg_forgetting"] = _compute_avg_forgetting(task_inc_test_history)
        metrics["task_backward_transfer"] = _compute_backward_transfer(task_inc_test_history)
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Cortex synthetic evaluations")
    parser.add_argument(
        "--task",
        choices=[
            "delayed_recall",
            "majority",
            "majority_headpad",
            "dyck",
            "two_needle_xor_fast",
            "assoc_recall_fast",
            "sequential_mnist",
            "permuted_sequential_mnist",
            "noisy_sequential_mnist",
            "delayed_sequential_mnist",
            "split_mnist",
            "permuted_mnist_sequence",
        ],
        required=True,
    )
    # Build stack choices dynamically from the registry so new entries in STACKS are auto-discovered.
    stack_choices = sorted(list(STACKS.keys())) + ["all"]
    parser.add_argument("--stack", choices=stack_choices, default="all")
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=None)
    parser.add_argument("--weight-decay", type=float, default=None)
    parser.add_argument("--num-samples", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--deterministic",
        action="store_true",
        help="Enable deterministic CUDA/torch settings (useful for A/B backend parity).",
    )
    parser.add_argument(
        "--axons-parity-probe",
        type=int,
        default=0,
        help=(
            "If >0 and the stack uses Axons, every N epochs run a no-op parity check on one minibatch "
            "(compute grads with PyTorch and Triton backends back-to-back) and log max grad diff."
        ),
    )
    parser.add_argument("--log-level", type=str, default="INFO", help="Logging level (DEBUG, INFO, WARNING, ERROR)")
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=0,
        help=(
            "If >0, process sequences in chunks of this many timesteps and detach state between chunks "
            "(TBPTT on the last chunk only). Applies to any stack."
        ),
    )
    parser.add_argument(
        "--axon-lr-mult",
        type=float,
        default=1.0,
        help=(
            "If !=1, multiply LR of Axon dynamics/input params (nu_log, theta_log, w1, w2). "
            "Useful to accelerate Axon learning without affecting the rest of the model."
        ),
    )
    parser.add_argument(
        "--axon-weight-decay",
        type=float,
        default=None,
        help=(
            "If set, override weight_decay just for Axon dynamics/input params (nu_log, theta_log, w1, w2). "
            "Recommended: 0.0 to avoid shrinking retention on long-horizon tasks."
        ),
    )
    parser.add_argument(
        "--rtu-disable-traces-last-chunk",
        action="store_true",
        help=(
            "Sanity check: zero carried RTU streaming traces right before the final gradient-bearing chunk. "
            "Disables boundary-correction terms so delayed_recall should degrade under chunking."
        ),
    )
    parser.add_argument(
        "--reset-state-before-last-chunk",
        action="store_true",
        help=(
            "Diagnostic: set state=None immediately before the final gradient-bearing chunk when chunking is on. "
            "Removes information propagated from earlier chunks; majority and delayed_recall should drop toward chance."
        ),
    )
    parser.add_argument(
        "--replay-examples-per-task",
        type=int,
        default=0,
        help="If >0 on continual tasks, rehearse this many stored train examples from each prior task.",
    )
    args = parser.parse_args()

    # Configure logging once
    level = getattr(logging, args.log_level.upper(), logging.INFO)
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=level,
            format="[%(asctime)s] %(levelname)s - %(message)s",
            datefmt="%H:%M:%S",
        )
    else:
        logging.getLogger().setLevel(level)

    seed_everything(args.seed)
    if args.deterministic:
        enable_determinism()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    logging.info("device=%s seed=%d", device, args.seed)

    task = make_task(args.task, num_samples=args.num_samples, seed=args.seed)

    to_run: Dict[str, StackSpec]
    if args.stack == "all":
        to_run = STACKS
    else:
        to_run = {args.stack: STACKS[args.stack]}

    results: Dict[str, Dict[str, float]] = {}
    for name, spec in to_run.items():
        logging.info("starting stack=%s d_hidden=%d", name, spec.d_hidden)
        build_kwargs = {}
        if name == "tissue":
            build_kwargs = {"task_name": task.name, "seed": args.seed}
        stack = spec.builder(**build_kwargs).to(device)
        if args.lr is None:
            effective_lr = float(spec.default_lr) if spec.default_lr is not None else 1e-3
        else:
            effective_lr = float(args.lr)
        logging.info("stack=%s effective_lr=%.6f", name, effective_lr)
        if isinstance(task, ContinualTaskSpec):
            metrics = train_continual(
                stack=stack,
                d_hidden=spec.d_hidden,
                task=task,
                device=device,
                epochs=args.epochs,
                batch_size=args.batch_size,
                lr=effective_lr,
                weight_decay=args.weight_decay,
                axon_lr_mult=args.axon_lr_mult,
                axon_weight_decay=args.axon_weight_decay,
                chunk_size=args.chunk_size if args.chunk_size > 0 else None,
                rtu_disable_traces_last_chunk=args.rtu_disable_traces_last_chunk,
                reset_state_before_last_chunk=args.reset_state_before_last_chunk,
                axons_parity_probe=args.axons_parity_probe,
                replay_examples_per_task=args.replay_examples_per_task,
            )
        else:
            metrics = train_one(
                stack=stack,
                d_hidden=spec.d_hidden,
                task=task,
                device=device,
                epochs=args.epochs,
                batch_size=args.batch_size,
                lr=effective_lr,
                weight_decay=args.weight_decay,
                axon_lr_mult=args.axon_lr_mult,
                axon_weight_decay=args.axon_weight_decay,
                chunk_size=args.chunk_size if args.chunk_size > 0 else None,
                rtu_disable_traces_last_chunk=args.rtu_disable_traces_last_chunk,
                reset_state_before_last_chunk=args.reset_state_before_last_chunk,
                axons_parity_probe=args.axons_parity_probe,
            )
        results[name] = metrics
        logging.info(
            "finished stack=%s val_acc=%.4f test_acc=%.4f test_loss=%.4f",
            name,
            metrics["val_acc"],
            metrics["test_acc"],
            metrics["test_loss"],
        )

    # Pretty print
    logging.info("summary task=%s results=%s", task.name, results)


if __name__ == "__main__":
    main()
