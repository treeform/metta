# Loss Wrapper

How the metta loss wrapper integrates with the `glp` package.

## Two-Layer Architecture

The loss system has two layers:

| Layer | Package | Knows about metta? |
|---|---|---|
| **Portable losses** | `packages/glp/` | No |
| **Metta wrapper** | `metta/rl/loss/` | Yes |

**GLP** implements the math: PPO actor/critic clipping, V-trace advantages, GAE, GTD(λ), diff-horde,
discounted sums (CPU/CUDA/MPS), EMA prediction, and a loss protocol (`glp.core.loss.Loss`). It depends only on
torch, pydantic, tensordict, and einops. It has no knowledge of metta's policies, trajectory isolation, slices, replay
buffers, scheduling, or DDP.

**The metta wrapper** bridges GLP into the training harness. It feeds configs, resolves the active policy from
the current trajectory slice, adapts the context/runtime objects, routes rollout tensors, and re-resolves the portable
config whenever slice details change.

## What Lives Where

### Stays in GLP

- Loss forward math (clipped surrogate, value loss, entropy, advantage computation, EMA update)
- `LossConfig` / `LossTrainInput` / `LossStepResult` / `ReplayFieldSpec` dataclasses
- `Loss` base class with `run_train`, `run_rollout_preprocess`, `run_rollout_postprocess`, `on_epoch_start`,
  `on_train_phase_end`, `replay_field_specs`, `required_policy_output_keys`
- `state_dict` / `load_state_dict` for portable algorithmic state
- Native kernels for V-trace (`glp._C`) and discounted sums (`discounted_sum_cuda`)

### Added by the metta wrapper

- **Config construction**: `PPOActorConfig`, `PPOCriticConfig`, `EMAConfig` (metta-side Pydantic configs) build the
  corresponding `PortablePPOActorLossConfig`, `PortablePPOCriticLossConfig`, `PortableEMALossConfig` and pass them into
  `PortableLossWrapper`.
- **Config re-resolution on slice change**: `portable_config_resolver.resolve_portable_cfg` is called on every sync and
  reads the current slice's `AdvantageConfig` to update gamma, GAE λ, V-trace clips, and reward centering on the
  portable critic config.
- **Policy resolution**: The wrapper resolves `self.policy` from the current trajectory slice's `primary_policy` via
  `PolicyAssetRegistry`, so GLP sees the right policy without knowing about multi-policy training.
- **Runtime adaptation**: The critic wrapper provides a `_PortablePPOCriticRuntime` that exposes `total_agents` and
  `avg_reward` from the metta context, satisfying the portable critic's runtime protocol.
- **Rollout TD routing**: The critic's `rollout_td_selector` extracts the primary policy's sub-TensorDict from the
  rollout data so the portable loss sees the right timesteps.
- **DDP unwrap**: The EMA wrapper's `policy_adapter` strips `DistributedPolicy` so GLP sees the raw module.
- **Experience spec bridging**: `PortableLossWrapper.get_experience_spec` converts portable `ReplayFieldSpec` tuples
  into torchrl `Composite` specs for the metta experience buffer.
- **shared_loss_data merge**: The wrapper unpacks metta's `shared_loss_data` TensorDict into `LossTrainInput` and merges
  `LossStepResult.shared_td` back, preserving reserved keys (`sampled_mb`, `policy_td`, `indices`).
- **Scheduling gates**: The base `Loss` class checks `_loss_gate_allows` before calling any hook, gating the portable
  loss without it needing to know about `LossRunGate`.
- **Metric tracking**: `LossStepResult.metrics` are recorded into `loss_tracker` for W&B logging.
- **Checkpoint nesting**: Portable loss state is stored under `_portable_loss_state` inside the metta loss's
  `state_dict`.

## Config Flow

```
Recipe (PPOCriticConfig)
  │
  ├── create() builds PortablePPOCriticLossConfig with placeholder gamma/gae_lambda
  │   and passes it as portable_base_cfg to PortableLossWrapper
  │
  └── PortableLossWrapper._sync_portable_loss()  [called before every hook/train step]
      │
      └── resolve_portable_cfg(base_cfg, loss, context)
          │
          ├── Reads context.current_slice_cfg.advantage  (if set)
          │   └── Fills gamma, gae_lambda, vtrace_rho_clip, vtrace_c_clip,
          │       reward_centering_enabled, reward_centering_beta
          │
          └── Falls back to loss.trainer_cfg.advantage  (if no active slice)
```

The base config is a **template**. The resolver produces a **fresh copy** with slice-specific overrides before every
portable call. This means different trajectory slices can have different gamma/λ/V-trace settings and the same portable
critic instance handles all of them correctly.

For PPO actor and EMA, the resolver just deep-copies the base config (no slice-dependent fields today).

## Adding a New Portable Loss

To wrap a new GLP loss:

1. Define the portable loss class and config in `packages/glp/`.
2. Create a metta config in `metta/rl/loss/` that builds the portable config and returns a `PortableLossWrapper`.
3. If the portable config has fields that depend on the active slice, register a resolver in
   `portable_config_resolver._PORTABLE_CFG_RESOLVERS`.

Minimal example:

```python
# metta/rl/loss/my_loss.py
from glp.my_loss import MyPortableLoss, MyPortableLossConfig
from metta.rl.loss.loss import LossConfig
from metta.rl.loss.portable_config_resolver import resolve_portable_cfg
from metta.rl.loss.portable_wrapper import PortableLossWrapper

class MyLossConfig(LossConfig):
    coef: float = 1.0

    def create(self, policy_assets, trainer_cfg, env, device, instance_name):
        portable_cfg = MyPortableLossConfig(coef=self.coef)
        return PortableLossWrapper(
            policy_assets, trainer_cfg, env, device, instance_name, self,
            portable_loss=MyPortableLoss(device=device, cfg=portable_cfg),
            portable_base_cfg=portable_cfg,
            portable_cfg_resolver=resolve_portable_cfg,
        )
```

If the portable config needs slice-aware resolution, add a resolver:

```python
# metta/rl/loss/portable_config_resolver.py
def _resolve_my_loss_cfg(*, base_cfg, loss, context):
    slice_thing = _read_from_slice(loss=loss, context=context)
    return base_cfg.model_copy(update={"thing": slice_thing})

_PORTABLE_CFG_RESOLVERS[MyPortableLossConfig] = _resolve_my_loss_cfg
```

## Optional Wrapper Hooks

`PortableLossWrapper` accepts several optional callables to customize behavior without subclassing:

| Parameter | Type | Purpose |
|---|---|---|
| `portable_runtime_adapter` | `(ComponentContext) -> Any` | Transform the metta context into whatever runtime object the portable loss expects |
| `rollout_td_selector` | `(TensorDict, ComponentContext) -> TensorDict` | Select which sub-TensorDict the portable loss sees during rollout |
| `policy_adapter` | `(Any) -> Any` | Transform the policy before passing to the portable loss (e.g. DDP unwrap) |
| `on_train_phase_end_hook` | `(Loss, ComponentContext) -> None` | Run metta-specific logic after the portable loss's `on_train_phase_end` |
| `merge_shared_in_place` | `bool` | When `True`, update `shared_loss_data` in-place instead of allocating a new TensorDict (used by critic to pass advantages to actor) |

## Key Files

| File | Role |
|---|---|
| `loss.py` | Base `Loss` class: harness adapter, scheduling gates, context/policy resolution, portable delegation |
| `losses.py` | `LossesConfig`: ordered dict of loss configs, execution order, vibe-action reconciliation |
| `portable_wrapper.py` | `PortableLossWrapper`: generic host for any GLP loss, config refresh, hook adapters |
| `portable_config_resolver.py` | `resolve_portable_cfg`: per-type config resolvers that read slice state |
| `ppo_actor.py` | `PPOActorConfig` → portable PPO actor + wrapper |
| `ppo_critic.py` | `PPOCriticConfig` → portable PPO critic + wrapper + runtime adapter + explained variance hook |
| `ema.py` | `EMAConfig` → portable EMA + wrapper + DDP policy adapter |
