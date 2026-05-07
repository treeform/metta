# GLP

Composable loss functions for reinforcement learning.

GLP lets you compose independent loss objectives on top of each other.
Each loss is a self-contained unit with a clean contract — it declares what it needs,
trains on what it's given, and stays agnostic to how the training harness orchestrates
policies. The goal is to make it trivial for coding agents and researchers to mix, stack,
and swap losses when experimenting.

## Design overview

The central abstraction is the `Loss` base class. A loss does not own or forward
policies — the harness does that. This separation exists so the harness is free to
batch, group, or shard policies however it likes, while the loss logic remains
completely independent of those decisions.

All data flows through **TensorDicts**. Losses are told (via their config) which
string keys to read from and write to those TensorDicts. Because the harness controls
what goes into a TensorDict, losses can operate on anything the harness can surface:
final policy outputs, intermediate activations at arbitrary layers, replay buffer
fields, or cross-loss scratch values. This makes it straightforward to add, say, a
predictive loss on a hidden representation without changing any other loss or the
harness itself.

## The `Loss` contract

Every loss subclasses `Loss` (a dataclass + ABC) and implements up to three critical
methods. The only abstract one is `run_train`; the other two are optional hooks with
default no-op implementations.

### `run_train(step, context) -> LossStepResult`

The core training step. Receives a `LossTrainInput` containing:

| Field | Purpose |
|---|---|
| `train_td` | Fresh forward-pass outputs for the current minibatch (e.g. `log_prob`, `values`, `entropy`). |
| `minibatch_td` | The sampled replay rows — stored rollout data (old log-probs, rewards, dones, etc.). |
| `shared_td` | A cross-loss scratch space that threads through losses in registry order. One loss writes advantages here; the next reads them. |
| `scalars` | Scalar metadata: `epoch`, `agent_step`, `mb_idx`. |
| `indices` | Optional replay buffer indices for in-place updates. |

Returns a `LossStepResult` with the scalar `loss`, the (possibly updated) `shared_td`,
a metrics dict, and an optional `stop_update_epoch` flag.

### `run_rollout_preprocess(td, context)`

Called **before** the policy forward pass during rollouts. Mutates the rollout
TensorDict in place to inject or transform observations before the policy sees them.

### `run_rollout_postprocess(td, context)`

Called **after** the policy forward pass during rollouts. Mutates the rollout
TensorDict in place — for example, the PPO critic uses this hook to write its reward
baseline into the rollout data.

Together, these two hooks let a loss shape the inputs and outputs of a policy forward
pass without owning the forward call itself. The harness remains in full control of
when and how policies are forwarded, which is important when policies need to be
grouped, batched, or run on different devices.

## Declaring requirements

Losses don't reach into the harness for what they need — they declare it up front.

### Configuration (`LossConfig`)

Every loss has a Pydantic config that specifies its hyperparameters **and** the
TensorDict keys it operates on. Keys are plain strings on the config, not hardcoded
constants. This means the same loss class can be instantiated twice with different key
bindings to read from different parts of the TensorDict:

```python
class PPOActorLossConfig(LossConfig):
    clip_coef: float
    ent_coef: float
    log_prob_key: str        # which key in train_td holds new log-probs
    entropy_key: str         # which key holds entropy
    advantages_key: str      # which key in shared_td holds advantages
    ...
```

`LossConfig` uses `extra = "forbid"` — typos in config fields fail loudly at
construction time rather than silently passing through.

### `replay_field_specs() -> tuple[ReplayFieldSpec, ...]`

Declares which keys the loss needs stored in the replay buffer, along with their dtype
and whether they are continuous or discrete. The harness uses this to allocate replay
storage before training begins:

```python
def replay_field_specs(self):
    return (
        ReplayFieldSpec(key=self.cfg.log_prob_key, kind="continuous", dtype=torch.float32),
        ReplayFieldSpec(key="action_type", kind="discrete", dtype=torch.int32),
    )
```

### `required_policy_output_keys() -> set[str]`

Declares which keys the loss expects the policy to produce during the forward pass.
The harness can use this to validate wiring before training starts.

## Composing losses with `LossRegistry`

`LossRegistry` is an ordered collection of named loss configs. Execution order matters
because losses communicate through `shared_td` — the critic computes advantages and
writes them into `shared_td`, then the actor reads them out. The registry preserves
insertion order to make this dependency explicit:

```python
registry = LossRegistry()
registry.add("critic", PPOCriticLossConfig(...))
registry.add("actor", PPOActorLossConfig(...))
# actor reads advantages that critic wrote into shared_td
```

Losses can be added, replaced, or removed at any point before training, which makes it
easy to swap objectives in experiment configs.

## Lifecycle hooks

Beyond the three core methods, the base class provides optional lifecycle hooks:

- **`on_epoch_start(context)`** — reset per-epoch accumulators (e.g. KL tracking).
- **`on_train_phase_end(context)`** — post-training-phase bookkeeping.

## State management

Losses can hold algorithmic state (running averages, EMA parameters, etc.) that needs
to survive checkpoints. The API mirrors `torch.nn.Module`:

```python
self.register_state_attr("running_mean", "running_var")
```

`state_dict()` and `load_state_dict()` then handle serialization automatically.

## Constructor

Concrete losses take keyword-only arguments:

| Argument | Required | Purpose |
|---|---|---|
| `device` | yes | Target device for tensors. |
| `cfg` | yes | The Pydantic config for this loss. |
| `policy` | no | An `nn.Module` reference, attached by the harness. |
| `replay` | no | Attached later via `attach_replay_buffer()`. |

## Included losses

| Loss | Description |
|---|---|
| `PPOCriticLoss` | GAE / V-trace advantage estimation, value-function clipping, and replay buffer updates. Writes advantages into `shared_td` for downstream losses. |
| `PPOActorLoss` | Clipped surrogate policy gradient with entropy bonus and KL-based early stopping. Reads advantages from `shared_td`. |
| `EMALoss` | Exponential moving average self-distillation — maintains a target network and applies an MSE loss between online and target predictions. |

## CUDA extensions

The package includes C++/CUDA extensions for performance-critical primitives:

- **Discounted sum** — forward and backward CUDA kernels for GAE-style temporal
  accumulations (`discounted_sum_cuda.py`, `discounted_sum_kernels.cu`).
- **Advantage computation** — fused advantage kernel registered as a custom
  `torch.ops.glp` operator.

These are built by `setup.py` when a CUDA toolchain is available. Set
`FORCE_CUDA=1` to require CUDA kernels, or `FORCE_CUDA=0` to force a CPU-only
build. Pure-PyTorch fallbacks are available for CPU and MPS.
