# Fabric Findings

## Goal

This note tracks what has actually helped the standalone fabric approach, what has not helped much so far, and what the current validation bar is.

The final success criterion remains:

- the fabric stack should train successfully on the tasks in `packages/cortex/evaluations`
- in particular, it must stop being weak on `majority`, not just pass smoke runs

## Exact Stream-Mode MNIST Status

The fabric runtime now defaults to exact `stream` execution with a persisted
visible cell snapshot in state:

- `state["cells"]: [B, N, H]`

This makes sequence execution semantically match repeated single-step
streaming calls, but it is materially slower than the older `diffusion` path
because the MNIST sequence length becomes a real recurrent scan.

With the exact stream semantics, `K=1`, `seed=42`, `batch_size=192`, and a
reduced budget chosen to make several MNIST tasks tractable under the new
runtime:

- `sequential_mnist`, `epochs=3`, `num_samples=3000`
  - `val_acc = 0.3584`
  - `test_acc = 0.3465`
- `permuted_sequential_mnist`, `epochs=3`, `num_samples=3000`
  - `val_acc = 0.2944`
  - `test_acc = 0.2924`
- `noisy_sequential_mnist`, `epochs=3`, `num_samples=3000`
  - `val_acc = 0.2080`
  - `test_acc = 0.2116`
- `delayed_sequential_mnist`, `epochs=3`, `num_samples=3000`
  - `val_acc = 0.1234`
  - `test_acc = 0.1350`
- `permuted_mnist_sequence`, `epochs=2` per task, `num_samples=500` per task
  - `val_acc = 0.2098`
  - `test_acc = 0.2109`
  - `avg_forgetting = 0.0`
  - `backward_transfer = 0.0488`

Interpretation:

- exact stream-mode fabric still learns on the main MNIST sequence variants
- the exact stream semantics are noticeably harder than the earlier batched
  diffusion execution under similar optimizer settings
- delayed-input MNIST remains the hardest of the rerun single-task variants
- the continual permuted-MNIST sequence still shows positive backward transfer,
  but overall accuracy is lower than the older diffusion-mode numbers

These stream-mode numbers should be treated as the current semantic reference
for the exact fabric execution. The older MNIST numbers below are still useful
as diffusion-mode reference points, but they are no longer the canonical fabric
semantics.

## Legacy Diffusion-Mode Reference Status

The public `packages/cortex/evaluations/run.py` path now has a checked-in
task-aware fabric preset plus a fabric-specific default learning rate.

With:

- pure `sLSTM` fabric
- `cell_hidden_size = 16`
- `width = 3`, `height = 16`
- `default_k = 1`
- `family_init_noise_std = 0.05`
- default fabric `lr = 2e-3`

the current reproducible results are:

- `delayed_recall`, `epochs=3`, `num_samples=2000`, `seed=42`
  - `val_acc = 1.0`
  - `test_acc = 1.0`
- `two_needle_xor_fast`, `epochs=5`, `num_samples=2000`, `seed=42`
  - `val_acc = 1.0`
  - `test_acc = 1.0`
- `sequential_mnist`, `epochs=3`, `num_samples=10000`, `seed=42`
  - `val_acc = 0.5468`
  - `test_acc = 0.5458`

For `sequential_mnist`, the current task-aware preset disables wraparound:

- `wrap = False`

This was slightly better than the wrapped version and is now the checked-in
default for that task.

A longer seq-MNIST run on the same `3x16`, `hidden=16`, `wrap=False` fabric
showed that the model is still learning meaningfully:

- `epochs=8`, `num_samples=10000`
  - `val_acc = 0.7578`
  - `test_acc = 0.7570`

So seq-MNIST is not flat anymore, but it still needs more capacity or more
careful training to approach the desired 90%+ range.

## Extended Eval Status

The evaluation harness now also supports harder MNIST-sequence variants plus
two continual-learning task sequences:

- `permuted_sequential_mnist`
- `noisy_sequential_mnist`
- `delayed_sequential_mnist`
- `split_mnist`
- `permuted_mnist_sequence`

Current fabric baselines with the checked-in fabric preset (`3x16`, pure
`sLSTM`, `hidden=16`, `wrap=False`, `lr=2e-3`, `seed=42`) are:

- `permuted_sequential_mnist`, `epochs=3`, `num_samples=10000`
  - `val_acc = 0.4214`
  - `test_acc = 0.4307`
- `noisy_sequential_mnist`, `epochs=3`, `num_samples=10000`
  - `val_acc = 0.4276`
  - `test_acc = 0.4398`
- `delayed_sequential_mnist`, `epochs=3`, `num_samples=10000`
  - `val_acc = 0.2924`
  - `test_acc = 0.2935`
- `split_mnist`, `epochs=2` per task, `num_samples=1000` per task
  - `final mean val_acc = 0.0986`
  - `final mean test_acc = 0.1018`
  - `avg_forgetting = 0.5089`
- `permuted_mnist_sequence`, `epochs=2` per task, `num_samples=1000` per task
  - `final mean val_acc = 0.2400`
  - `final mean test_acc = 0.2417`
  - `avg_forgetting = 0.0`
  - `backward_transfer = 0.0481`

Interpretation:

- the fabric is learning on the harder single-task sequence variants, but they
  are meaningfully harder than plain seq-MNIST
- delayed-input seq-MNIST is the hardest of the current single-task variants
- continual split-MNIST remains very weak and currently shows strong
  catastrophic forgetting
- continual permuted-MNIST is more stable than split-MNIST, but still far from
  strong continual performance

## Corrected Continual-Learning Read

The first `split_mnist` read was too blunt because it only reported the
class-incremental metric. That is valid, but it is not the whole story.

The harness now also reports task-incremental accuracy for split-style tasks by
masking evaluation to the current task's label subset.

With `epochs=3` per task and `num_samples=1000` per task:

- fabric, class-incremental:
  - `test_acc = 0.1018`
  - `avg_forgetting = 0.5182`
- fabric, task-incremental:
  - `task_test_acc = 0.5114`
  - `task_avg_forgetting = 0.0088`
- plain `sLSTM`, class-incremental:
  - `test_acc = 0.0982`
  - `avg_forgetting = 0.5094`
- plain `sLSTM`, task-incremental:
  - `task_test_acc = 0.5054`
  - `task_avg_forgetting = 0.1048`

Interpretation:

- in class-incremental Split-MNIST, both fabric and the plain `sLSTM` baseline
  are effectively near chance after the full task sequence
- that does **not** mean the fabric completely forgot how to separate the old
  task pairs
- under task-incremental evaluation, both are around `0.5`, and fabric shows
  much less measured forgetting than the plain `sLSTM` stack on this setup

So the original “everything goes to zero” result was real for the
class-incremental protocol, but misleading as a general forgetting claim.

## Baseline Comparisons

### Important Protocol Caveat

The current MNIST harness still feeds pixel values as discrete tokens through an
embedding layer. That makes comparisons **fair inside this harness**, but it is
not yet the same input protocol used by many canonical seq-MNIST papers, which
often feed scalar pixel intensities directly.

So:

- fabric vs other stacks in this harness is meaningful
- direct comparisons to literature-style LSTM numbers are still not apples to
  apples yet

### Permuted seq-MNIST

With `epochs=8`, `num_samples=10000`, `seed=42`:

- fabric:
  - `val_acc = 0.5712`
  - `test_acc = 0.5626`
- plain `sLSTM`:
  - `val_acc = 0.4710`
  - `test_acc = 0.4720`
- direct `nn.LSTM` baseline:
  - `val_acc = 0.5694`
  - `test_acc = 0.5806`

So on this harder sequence-memory variant:

- fabric clearly beat the plain `sLSTM` stack
- fabric was roughly competitive with a direct `nn.LSTM`, but did not beat it
  on this run

That is a healthier scientific conclusion than “fabric beats all recurrent
baselines.”

### Ordered seq-MNIST Under The Current Tokenized Harness

With `epochs=8`, `num_samples=10000`, `seed=42`:

- fabric:
  - `test_acc = 0.7570` from the earlier longer run
- direct `nn.LSTM` baseline:
  - `test_acc = 0.1135`

This direct LSTM result is a warning sign about the harness, not evidence that
LSTM is intrinsically weak on seq-MNIST. Under the current tokenized-input
protocol, this particular baseline is not behaving like the canonical
literature-style seq-MNIST LSTM.

### Permuted-MNIST Task Sequence

With `epochs=2` per task, `num_samples=1000` per task, `seed=42`:

- fabric:
  - `test_acc = 0.2420`
  - `avg_forgetting = 0.0`
  - `backward_transfer = 0.0481`
- plain `sLSTM`:
  - `test_acc = 0.1485`
  - `avg_forgetting = 0.0153`
  - `backward_transfer = -0.0148`
- direct `nn.LSTM` with fixed-budget replay (`200` replay examples per prior task):
  - `test_acc = 0.2164`
  - `avg_forgetting = 0.0039`
  - `backward_transfer = 0.0296`

So the current fabric is materially better than the plain `sLSTM` stack on the
permuted continual-learning sequence too, and it still edges out the stronger
fixed-budget replay baseline in this setup.

### Split-MNIST With Fixed-Budget Replay

With `epochs=3` per task, `num_samples=1000` per task, `seed=42`,
`replay_examples_per_task=200`:

- direct `nn.LSTM`, class-incremental:
  - `test_acc = 0.1018`
  - `avg_forgetting = 0.5209`
- direct `nn.LSTM`, task-incremental:
  - `task_test_acc = 0.5093`
  - `task_avg_forgetting = 0.0115`

This is very close to the current fabric numbers on the same corrected
protocol, so the evidence here is:

- class-incremental Split-MNIST remains hard for all of the current low-budget
  baselines
- under task-incremental evaluation, fabric and the stronger replay baseline
  are very similar

## What Seems Structurally Right

### 1. Every recurrent cell should remain its own tiny RNN

This is the most important constraint.

What has held up:

- each recurrent fabric cell keeps its own parameter slice within its family
- execution is still vectorized across the cell axis by batching those parameter slices
- family count stays small, but cells do not collapse into one shared recurrent kernel

What did not feel right:

- a shared-family rewrite that turned many cells into one effective recurrent module

The fabric works best when individuality is preserved at the cell level and parallelism comes from batched execution, not from removing per-cell recurrence.

### 2. Input should enter through boundary cells, not direct message injection

The cleaner interface is:

- project the external input at each timestep into multiple boundary input cells
- treat those input cells as linear non-recurrent cells
- keep those input-cell values fixed during inner thinking steps `K`

This is better than treating external input as a special message bias added repeatedly inside the fabric.

Why it seems right:

- it matches the intended anatomy story
- nearby recurrent cells can read the same boundary cell values during multiple thinking steps
- it gives the fabric a real source population instead of an invisible side-channel

### 3. Output should also be represented as boundary cells

The useful interpretation so far is:

- output cells are boundary sink cells
- they are not recurrent RNN cells
- they are produced from local fabric messages through a learned linear projection
- readout heads pool from those output cells

This is more anatomically coherent than reading directly from arbitrary hidden cells deep inside the fabric.

### 4. Input should stay fixed during inner thinking

This seems important enough to treat as a design rule:

- for one outer timestep `t`, the projected input boundary-cell values stay fixed across all inner steps `k = 1..K`

That turns inner thinking into actual local processing of one presented input, rather than a moving target that changes within the same outer step.

### 5. Boundary cells should have source/sink roles in the initial graph

Just clamping input cells and linearly updating output cells is not enough.

The initial sparse mask should reflect boundary roles too:

- input cells should behave like sources
- output cells should behave like sinks

The current working interpretation is:

- input cells do not need incoming edges
- output cells should not be allowed to send messages back into the fabric

This matches the idea that boundary cells are interface cells, not ordinary recurrent fabric cells.

### 6. Small-family mixed fabrics are still the right starting point

The current sample experiment uses:

- `sLSTM`
- `AxonCell`

This remains a good reference pair because:

- it preserves the “real family types” requirement
- it gives one more classical gated family and one Axon/RTU-style family
- it still keeps the implementation manageable with a constant-size family dispatch

### 7. Tiny cells need gentle initialization

For very small hidden sizes like `4` or `8`, the following choices have looked more stable:

- coherent per-family initialization, then optional tiny per-cell noise
- one head for tiny `sLSTM` cells instead of over-fragmenting them
- zero or very small cell-specific bias injection at startup

This reduces the chance that the cell dynamics are dominated by initialization quirks rather than learning.

### 8. Per-cell identity needs an actual learning signal, not only structural individuality

Two changes have now proven important together:

- non-zero per-cell parameter noise at initialization
- a non-zero slot-to-cell bias projection so geometry affects the cell update path, not only attention queries

What failed repeatedly:

- pure `sLSTM` fabric with `family_init_noise_std = 0.0`
- identical tiny cells with no initial cell-specific bias entering the recurrent update path

What worked:

- `family_init_noise_std = 0.05`
- small but non-zero `cell_bias_proj` initialization in the runtime

The lesson is that "every cell is its own small RNN" cannot remain only a bookkeeping fact. The runtime must preserve enough cell-specific signal at initialization for those separate parameter banks to matter during learning.

## What Has Helped Conceptually But Still Needs More Validation

## Fabric Visualizer

The standalone fabric package now includes a local anatomy visualizer that can
either export a self-contained HTML scene or run a tiny local UI server for
live spec tweaking.

Static export:

```bash
uv run --active python -m cortex.visualization.fabric --width 24 --height 16 --output /tmp/fabric.html
```

Interactive UI:

```bash
uv run --active python -m cortex.visualization.fabric --serve --port 8765
```

The UI is intentionally anatomy-first:

- it renders cells, boundary ports, and sparse connections directly from
  `FabricSpec`
- it supports both 2D and 3D fabrics from the same renderer
- it lets you change lattice shape, boundary widths, local radius, patch edges,
  family mix, and wraparound directly in the browser
- 3D fabrics can now be rotated directly in the browser by dragging the stage,
  with wheel zoom and a reset-orbit control

The visual style is deliberately futuristic and brain-like rather than a flat
debug plot, but it still preserves the actual fabric wiring and port structure.

### 1. Coarse regional sharing for `K/V`

The current communication bias:

- global `Q`
- coarse-region-shared `K/V`

still seems like the right default.

It gives:

- per-cell receiver identity through slot embeddings
- mild anatomical sender variation without per-cell projection weights

This has not been the main bottleneck so far.

### 2. More boundary cells may matter more than more depth

For these tasks, especially `majority`, it looks plausible that:

- having multiple input cells along a boundary
- having multiple output cells along a boundary

is more important than simply increasing geometric depth.

This still needs empirical confirmation, but it matches the intended “input becomes many cells” view.

### 3. Fabric `sLSTM` needs Triton-friendly head layout or it falls off a cliff

This is now a hard performance finding, not a vague hunch.

The simplest stable default is now:

- single-head fabric attention
- single-head fabric `sLSTM`

For fabric `sLSTM`, the big performance cliff is not primarily:

- `vmap` versus non-`vmap`
- Python module wrappers versus functional code

The dominant cliff is:

- whether `head_dim` is large enough for the Triton `sLSTM` sequence kernel

What the direct measurements showed on the fabric family path for `N=16`, `B=64`, `T=256`:

- current direct batched family update was only about `1.2x` faster than `functional_call + vmap` for `sLSTM`
- forcing `hidden=16` fabric `sLSTM` to `4` heads gave about `144 ms`
- using `1` head at the same `hidden=16` gave about `2.4 ms`

That is about a `60x` family-kernel speedup from head layout alone.

At the full fabric-stack level on the `packages/cortex/benchmarks/fabric.py` benchmark:

- `slstm`, `k=2`, `5x8`, `hc=16` with the older multi-head fabric attention path ran about `78.3 ms`
- `slstm`, `k=2`, `5x8`, `hc=16` with the simplified single-head fabric default now runs about `41.7 ms`
- `slstm_slow`, `k=2`, `5x8`, `hc=16`, forced `4` heads runs about `257.6 ms`

That is about a `6.2x` full-stack speedup from the older slow multi-head fabric regime to the new single-head default.

Practical conclusion:

- the fabric default should stay single-head unless an experiment shows a real benefit from more heads
- explicit family-level head overrides are still useful for experiments, but the default should be performance-aware

### 4. Batched functional kernels still matter, but only as a second-order lever

I tested the “batched functional parity kernel should beat `vmap`” hypothesis directly.

Measured on `N=16`, `B=64`, `T=256`:

- `AxonCell`: current batched path was about `1.1x` to `1.6x` faster than `vmap`
- `sLSTM`: current batched path was about `1.2x` to `1.25x` faster than `vmap`

So the hypothesis is directionally right, but it is not the dominant source of the large stack-vs-fabric gap anymore.

The bigger remaining split is:

- stack path: a few large fused kernels
- fabric path: repeated message-passing kernels plus sparse gathers plus one recurrent family call per thinking step

### 5. The fastest message path so far is a single-head neighbor-table gather, not window materialization

I tried two versions of a fabric message fast path:

- unfold / local-window materialization over the lattice
- single-head gather over a preflattened neighbor table with `index_select`

The unfold version could be made parity-correct, but it was slower because it still materialized large neighborhood views.

The current winner is:

- single-head fabric attention only
- `K/V` projected once per step
- one `index_select` over the flattened neighbor list for `K`
- one `index_select` over the flattened neighbor list for `V`
- logits / weights / weighted-sum computed directly on `[BT, N, M, D]`

This now has an explicit parity test against the older sparse reference math in `packages/cortex/tests/test_fabric_runtime.py`.

Measured on the `packages/cortex/benchmarks/fabric.py` benchmark:

- `mixed`, `k=0`, `5x8`, `hc=8`: about `22.4 ms -> 11.5 ms`
- `slstm`, `k=2`, `5x8`, `hc=16`: about `76.5 ms -> 43.7 ms`

So the message-path fast rewrite gave roughly:

- `1.9x` on the communication floor
- `1.75x` on the full `sLSTM` fabric benchmark

This is the current best “no fallback” communication path.

### 6. A fused CUDA sparse-message kernel moves the bottleneck again

The current CUDA path now uses a fused sparse message operator for fabric
communication instead of the old Python/Torch gather-softmax-reduce sequence.

What changed:

- the CUDA path fuses sparse neighbor traversal, logits, delay/distance masking,
  softmax, and weighted value reduction
- parity is tested against the current reference implementation in
  `packages/cortex/tests/test_fabric_runtime.py`
- the CPU/reference path remains available only for tests and non-CUDA use

Measured on the benchmark:

- `slstm`, `k=2`, `5x8`, `hc=16`
  - about `37.9 ms -> 21.2 ms`

So this fused message kernel gave another roughly `1.8x` full-benchmark
speedup on top of the earlier message-path simplifications.

### 7. Seq-MNIST currently runs into memory before it runs out of ideas

The first attempts to scale seq-MNIST capacity by simply widening the fabric
or increasing `k` hit GPU memory limits before they clearly improved accuracy.

Observed failure modes on the current L4 setup:

- `width = 4`, `height = 16`, `hidden = 16`, `batch_size = 96`
  - can OOM during message or family update
- `width = 5`, `height = 16`, `hidden = 16`, `input/output bands = 2`
  - can OOM even at `batch_size = 96`
- `hidden = 32` on `3x16`
  - can OOM during validation with the current message path
- `default_k = 2` on `3x16`, `hidden = 16`, `batch_size = 192`
  - can OOM in the Triton `sLSTM` sequence kernel

Practical conclusion:

- the current seq-MNIST bottleneck is not only optimization quality
- it is also activation memory from the combined message path plus batched
  `sLSTM` sequence kernel
- the next seq-MNIST improvement likely needs either:
  - more memory-efficient training settings, or
  - a more memory-efficient fabric message/update path

## Things That Did Not Clearly Help By Themselves

These changes did not obviously fix `majority` on their own:

- increasing local radius alone
- adding a few patch edges alone
- random family-mix guesses without stronger anatomy changes
- short low-budget sweeps on architectures that were already flat at chance

These may still matter in combination, but none of them was a clean fix by itself.

## Current Runtime Invariants

The runtime should continue to respect:

- no Python loop over `B`
- no Python loop over `T`
- no Python loop over flattened `B*T`
- no Python loop over cells `N`
- the only scaling loop in the main fabric runtime is over thinking steps `K`

Constant-size family dispatch is acceptable because it does not scale with `B`, `T`, or `N`.

## Current Validation State

### What has worked

- the standalone fabric stack builds and runs with real `sLSTM` and `AxonCell` families
- boundary input cells are now clamped across inner thinking
- output cells are explicit non-recurrent boundary cells
- the fabric runtime remains cell-axis batched
- delayed-recall-style behavior has been much easier to support than `majority`
- `two_needle_xor_fast` can be solved by a pure-`sLSTM` fabric once per-cell identity is strong enough

### What remains open

- `majority` is still the main bottleneck task
- improvements need to be judged on real evaluation training runs, not only smoke tests

## Current Best Majority Recipe

The best short-budget `majority` result so far is:

- width `5`, height `8`
- family types: `AxonCell` then `sLSTM`
- family mix `0.5 / 0.5`
- `cell_arrangement = "x_bands"`
- input boundary width `2`
- output boundary width `1`
- `local_radius = 2.5`
- `distance_logit_scale = 0.5`
- `readout_pool = "flatten"`
- `default_k = 2`

On the 1000-sample / 4-epoch evaluation probe, this configuration reached:

- `val_acc = 0.54`
- `test_acc = 0.56`

This is not yet strong enough, but it is the first fabric configuration that clearly beat the `0.5` test ceiling on `majority`.

## Current Hypothesis For Majority

The most plausible current hypothesis is:

- `majority` needs cleaner boundary source/sink structure plus enough boundary-cell width to build a useful distributed encoding of each timestep’s input
- recurrent interior cells then need enough stable capacity to accumulate over time, while output boundary cells read from the interior without feeding back into it

That is why the current iteration focus is:

- fixed input boundary cells
- sink-style output boundary cells
- source/sink initial connectivity
- continued tuning on `majority`

## Confirmed XOR Regime

The first confirmed strong `two_needle_xor_fast` result from the current standalone fabric implementation is:

- pure `sLSTM` fabric
- width `3`, height `16`
- input/output boundary width `1`
- `readout_pool = "flatten"`
- `wrap = True`
- `local_radius = 1.5`
- `distance_logit_scale = 0.5`
- `k_max = 2`, `default_k = 1`
- external hidden size `128`
- optimizer `AdamW(lr=2e-3, weight_decay=0.0)`
- batch size `32`
- `family_init_noise_std = 0.05`
- fabric/model seed `42`

Observed result:

- `best_val = 1.0`
- `test_acc = 1.0`

This is the strongest evidence so far that the fabric approach can solve more than delayed-recall-style tasks once cell identity is not washed out by overly symmetric initialization.

## Sequential MNIST Status

The evaluation harness now includes a `sequential_mnist` task.

Important observations so far:

- tiny 1-epoch probes on 1000 examples are not informative; even a plain `nn.LSTM` baseline stays near chance there
- treating MNIST pixels as discrete `0..255` tokens is a better evaluation default than the earlier scalar-feature variant for this harness
- a real 10k-example fabric run is now learning above chance on epoch 1, but is slow enough that speed/perf tuning still matters

Current best sequential-MNIST regime:

- pure `sLSTM` fabric
- width `3`, height `16`
- `wrap = True`
- `k_max = 2`, `default_k = 1`
- external hidden size `128`
- `family_init_noise_std = 0.05`
- optimizer `AdamW(lr=2e-3, weight_decay=0.0)`
- 10k train examples
- batch size `192`
- TF32 enabled
- pinned/prefetched DataLoaders with non-blocking host->device copies

Observed validation curve on that run:

- epoch 1: `train_acc = 0.1286`, `val_acc = 0.1894`
- epoch 2: `train_acc = 0.2318`, `val_acc = 0.2920`
- epoch 3: `train_acc = 0.3873`, `val_acc = 0.3936`
- epoch 4: `train_acc = 0.4492`, `val_acc = 0.4724`
- epoch 5: `train_acc = 0.4695`, `val_acc = 0.4410`

This is still far from the 90% target, but it is the clearest evidence so far that the standalone fabric can learn sequential-MNIST meaningfully rather than merely drift off chance.

## GPU / Runtime Notes

The recent seq-MNIST runs clarified a few runtime-level points:

- the fabric was already using CUDA; the issue was poor GPU feed/utilization, not CPU-only execution
- TF32 plus pinned/prefetched DataLoaders improved utilization materially and kept the learning-friendly FP32 optimization behavior
- switching the training loop to bf16 autocast improved utilization too, but hurt early optimization enough to be a net loss for now

Two bf16-related dtype bugs also showed up and are now fixed in the fabric runtime:

- family-update scatter into `y_next`
- final output-cell projection scatter into `y_out`

So the current recommendation is:

- keep TF32 and loader-side throughput fixes on
- keep the model itself in the more stable FP32 optimization path for now
- revisit bf16 only after the fabric runtime has better dtype coverage or stronger evidence that it helps convergence

## Performance Findings

The first useful benchmark now lives in `packages/cortex/benchmarks/fabric.py` and is exposed as:

```bash
uv run python packages/cortex/benchmarks/run.py fabric --device cuda
```

On an NVIDIA L4 with the current default fabric recipe (`5x8`, `hidden=8`, mixed `AxonCell+sLSTM`):

- `k=0`: `22.9 ms`, about `716k tok/s`
- `k=2`: `263.3 ms`, about `62k tok/s`
- `axon-only, k=2`: `70.7 ms`, about `232k tok/s`

For comparison, the existing small-stack baselines on the same `64 x 256 x 128` input are:

- `sLSTM` stack: about `3.2 ms`
- `Axons` stack: about `2.4 ms`

So the current fabric is still much slower than the comparable stacks, but the new benchmark makes it easy to quantify which part of the gap comes from anatomy/message passing and which part comes from the recurrent family choice.

### What the throughput sweep says

The direct forward sweep over `k` and lattice size is already clear:

- the `k=0` communication floor is about `22.5 ms` at `5x8`, `37.2 ms` at `7x8`, and `47.9 ms` at `9x8`
- `AxonCell` adds about `23-25 ms` per extra thinking step at `5x8`
- the mixed `AxonCell+sLSTM` fabric adds about `118-123 ms` per extra thinking step at `5x8`
- throughput drops roughly linearly with both `k` and lattice width in the current implementation

That means the runtime is paying for two different things:

- a nontrivial anatomy/message/readout floor even before any recurrent updates
- a much larger per-step cost from tiny `sLSTM` cells

### Why the fabric is slow right now

The profiler and family-isolation benchmarks point to one dominant reason:

- tiny `sLSTM` cells at `hidden_size=8` fall back to the unfused PyTorch recurrence path

Concrete evidence:

- `slstm-only 5x8, k=2`: about `250-264 ms`
- `axon-only 5x8, k=2`: about `70-71 ms`

So most of the current mixed-fabric slowdown is coming from `sLSTM`, not `AxonCell`.

### What improved performance already

Two implementation changes helped materially:

- replacing the old per-cell `functional_call + vmap` scaffold path with direct param-batched family kernels
- hoisting slot-derived projections and family index lookup out of the `K` loop

That reduced the default mixed fabric forward from roughly `334 ms` to roughly `255-263 ms` on the benchmark input. It is not enough yet, but it removed a clear layer of avoidable overhead.

### Highest-value remaining performance route

The next promising route is to get `sLSTM` off the tiny-head PyTorch path.

One concrete probe:

- `hidden=16`, default multi-head `sLSTM`: about `240 ms`
- `hidden=16`, forced one-head `sLSTM`: about `45.6 ms`

That is a `5x+` speedup from head layout alone. The reason is that the one-head version can use the fused Triton sequence kernel, while the tiny multi-head version cannot.

This does **not** solve the current default `hidden=8` case by itself, but it shows that the main `sLSTM` perf problem is not “fabric attention” in isolation. It is the lack of a good fused tiny-`sLSTM` path.

### GPU bug fixed while investigating perf

The fast `sLSTM` Triton path had a backward-wrapper bug in `packages/cortex/src/cortex/kernels/triton/slstm/torch/fwbw.py`:

- `_fwd_used_autocast` was missing
- `_dtype` was missing

Those are now set in `setup_context`, and the fast `one-head sLSTM` training probe no longer crashes in backward.

## Current Stability Sweep Findings

These are still short-budget probes, but a few trends are already visible.

### Majority

Short-budget `majority` runs remain weak:

- `mixed 5x8, k=1`, 1000 samples, 2 epochs: `val_acc=0.47`, `test_acc=0.53`
- `axon-only 5x8, k=2`, 1000 samples, 2 epochs: `val_acc=0.47`, `test_acc=0.53`

The longer `majority` run at 2000 samples / 4 epochs for `mixed 5x8, k=1` is also still near chance:

- `val_acc=0.475`, `test_acc=0.53`

So far, simply increasing `k` or switching to all-`AxonCell` has **not** produced a meaningful short-budget `majority` improvement.

### XOR

The current longer XOR sweep (`2000` samples, `6` epochs) is weaker than the earlier best regime:

- `slstm 3x16, k=1`: `val_acc=0.515`, `test_acc=0.515`
- `slstm 3x16, k=2`: `val_acc=0.515`, `test_acc=0.515`

But a short targeted probe still shows the architecture can move off chance:

- `slstm 3x16, hidden=8`, `1000` samples, `4` epochs: `val_acc=0.54`, `test_acc=0.59`

This reinforces that the current fabric remains sensitive to training budget and optimization details; the batched-family rewrite itself did **not** change the cell math.

### Memory / sweep hygiene

One important practical finding from the stability sweeps:

- large `majority` runs can OOM if multiple fabric configs are trained sequentially in the same process without aggressive cleanup

For long `majority` sweeps, the safer pattern is:

- one config per process, or
- explicit `del`, `gc.collect()`, and `torch.cuda.empty_cache()` between runs

Otherwise allocator residue makes the val/test phase look worse than the model actually is.

## Latest Message-Path Optimization

The best current no-fallback fabric message path is:

- single-head attention only
- one combined `K/V` projection per sender cell
- neighbor gather from the flat sparse neighbor table
- `bmm` for both:
  - `QK^T` logits
  - weighted `V` reduction

This replaced the earlier version that did:

- separate `K` and `V` projections
- broadcast multiply + sum for logits
- broadcast multiply + sum for value aggregation

### Measured impact

On the `slstm-only`, `5x8`, `hidden=16`, `k=2`, `B=64`, `T=256` benchmark case:

- full fabric forward: about `43.7 ms -> 36.8 ms`
- `k=0` floor: about `11.6 ms -> 9.1 ms`
- one message pass: about `11.1 ms -> 8.7 ms`

The parity tests still pass for both 2D and 3D anatomies:

- `test_fabric_message_fast_path_matches_sparse_reference_2d`
- `test_fabric_message_fast_path_matches_sparse_reference_3d`

### What still dominates inside `_compute_messages`

After the rewrite, the remaining hot pieces are still the attention reduction itself, not the small linear projections:

- combined `K/V` projection: about `0.4 ms`
- neighbor gathers: about `0.8 ms` each for `K` and `V`
- logits: about `1.9-2.3 ms`
- mask + softmax: about `1.1 ms`
- weighted value reduction: about `1.5-1.6 ms`

So the next major speedup would have to come from fusing or lowering the cost of the sparse attention reduction itself, not from further shaving the tiny per-cell projections.

## Width / Height Perf Sweep

This sweep used:

- `slstm-only` fabric
- `hidden_size=16`
- `d_hidden=128`
- `B=64`, `T=256`
- `k=0` and `k=2`
- `input_band_width=2`, `output_band_width=1`

Results:

| cells | width | height | params | k=0 ms | k=2 ms | tok/s |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 16 | 4 | 4 | 38,544 | 2.396 | 9.184 | 1,783,962 |
| 20 | 5 | 4 | 47,440 | 3.908 | 15.202 | 1,077,731 |
| 28 | 7 | 4 | 65,232 | 6.155 | 25.049 | 654,076 |
| 36 | 9 | 4 | 83,024 | 8.605 | 35.719 | 458,689 |
| 32 | 4 | 8 | 75,472 | 5.933 | 21.872 | 749,092 |
| 40 | 5 | 8 | 93,264 | 9.989 | 36.685 | 446,611 |
| 56 | 7 | 8 | 128,848 | 16.185 | 61.872 | 264,807 |
| 72 | 9 | 8 | 164,432 | 20.554 | 82.954 | 197,507 |
| 48 | 4 | 12 | 112,400 | 10.069 | 35.438 | 462,329 |
| 60 | 5 | 12 | 139,088 | 15.408 | 56.391 | 290,545 |
| 84 | 7 | 12 | 192,464 | 24.436 | 94.791 | 172,843 |
| 108 | 9 | 12 | 245,840 | 31.216 | 125.776 | 130,263 |
| 64 | 4 | 16 | 149,328 | 14.083 | 48.717 | 336,310 |
| 80 | 5 | 16 | 184,912 | 20.722 | 76.336 | 214,631 |
| 112 | 7 | 16 | 256,080 | 32.711 | 126.535 | 129,482 |
| 144 | 9 | 16 | 327,248 | 41.971 | 168.737 | 97,098 |

### What the sweep says

- Throughput drops smoothly with lattice size; there is no abrupt serialization cliff from width itself.
- The gap versus the stack baseline is still mostly the repeated sparse message passing, not loss of parallelism over cells.
- `k=0` already grows quickly with cell count, so the anatomy/message path remains a large fixed floor.
- `k=2` stays roughly linear in practice over this size range, which is consistent with the runtime still being parallel over cells but paying a memory-heavy sparse attention cost each step.
