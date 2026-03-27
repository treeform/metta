# Standalone Digital Cortical Fabric

## Scope

Subsystem: `cortex.fabric`

Reference:
- [formalization.md](../formalization.md)
- especially Section 15 for the fixed-query, masked local message-passing model

Planning note:
- this plan no longer treats fabric as a post-baseline General Agent Substrate backend
- the fabric should exist as a standalone Cortex feature with its own anatomy builders, runtime, tests, and adapters
- General Agent Substrate may consume the fabric later, but the fabric must not depend on General Agent Substrate work to exist

This workstream covers:

- anatomy construction for 2D and 3D fabrics
- sparse initial connectivity masks derived from anatomy
- a standalone fabric runtime with explicit inner thinking steps
- tiny per-cell recurrent dynamics parallelized over the cell axis
- generic input and readout adapters attached through designated cell sets

## Design Invariants

These are hard constraints for the first implementation.

### 1. Anatomy is only lattice, arrangement, and initial mask

In this plan, `anatomy` means only:

- the structure of the lattice
- the arrangement of cells on that lattice
- the initial sparse attention support graph

Anatomy does not include:

- Q/K/V sharing policy
- slot-embedding construction beyond any static ids it needs
- input or output attachment policy
- runtime `k`
- cell update equations

Those are separate layers built on top of anatomy.

### 2. The only runtime loop is over thinking steps `K`

The runtime must remain fully vectorized over `B x T`.
There must be:

- no Python loop over `B`
- no Python loop over `T`
- no Python loop over flattened `B*T`
- no Python loop over cells `N`

The only explicit runtime loop is:

- `for s in range(k_max):`

### 3. Fabric is cell-axis parallel

Cells are tiny in this design, with hidden size typically `4` or `8`.
That means the runtime must optimize for the cell axis `N` as the main parallel axis.

### 4. No dense `N x N` runtime attention mask

The runtime should use sparse neighborhood tables:

- `neighbor_idx[N, M]`
- `neighbor_valid[N, M]`

Communication cost should scale like `O(B*T*N*M)`, not `O(B*T*N^2)`.

### 5. At most two cell families in v1

The first implementation supports at most two cell families.
They should share:

- hidden width
- public width
- message width
- state layout shape

They may differ by parameter bank and small update details, but not by completely different tensor structure.

Important exception for the reference sample experiment:

- the sample experiment should use existing Cortex family types `sLSTM` and `AxonCell`
- a tiny constant-size dispatch over family type is acceptable for that case
- each family call must still remain fully vectorized over `B x T` and its assigned cells
- this exception does not relax the no-loop rule over `B`, `T`, `B*T`, or `N`

## Supported Anatomies

The first implementation should support two anatomy builders.

### `grid_2d`

A dense rectangular fabric sheet:

- shape: `width x height`
- coordinates: `(x, y)`
- default case

This is the recommended starting anatomy.

### `grid_3d`

A dense rectangular fabric volume:

- shape: `width x height x depth`
- coordinates: `(x, y, z)`

The runtime should not special-case 3D beyond coordinate dimension and neighborhood construction.

### Boundary behavior

Both anatomies support:

- `open` boundaries
- `wrap` boundaries with toroidal distance

### Extension seam

New anatomies should be addable later by emitting the same `AnatomySpec`.
Examples of later extensions:

- holed or sparse sheets
- anisotropic lattices
- multi-sheet or multi-block structures
- imported graph anatomies

The runtime should not need to change when a new anatomy builder is added.

## AnatomySpec

Every anatomy builder should compile to one runtime-facing static object:

```python
AnatomySpec(
    num_cells: int,
    coord_dim: int,
    coords: Tensor[N, D],
    cell_layout: Tensor[N],
    neighbor_idx: Tensor[N, M],
    neighbor_valid: Tensor[N, M],
    edge_type: Tensor[N, M],
    edge_delay: Tensor[N, M] | None,
    metadata: dict,
)
```

Field meanings:

- `coords`: lattice coordinates
- `cell_layout`: per-cell family or arrangement id
- `neighbor_idx`: sender ids for each receiver
- `neighbor_valid`: valid entries for padded neighbor slots
- `edge_type`: local vs patch edge labels
- `edge_delay`: optional delay in thinking steps for each edge

This object defines only static anatomy and initial connectivity.

## Communication Layout

Communication is separate from anatomy.
The first implementation should use one fixed communication layout:

- global `W_Q`
- coarse-group-shared `W_K`
- coarse-group-shared `W_V`

Receiver individuality comes from cell slot embeddings.
Sender-side variation comes from coarse projection groups derived from anatomy.

Recommended v1 defaults:

- `W_Q` shared globally across the whole fabric
- `W_K` shared within coarse nearby regions
- `W_V` shared within coarse nearby regions

This matches the intended bias:

- nearby regions may share sender projections
- the model does not explode into per-cell Q/K/V matrices

The communication layout should compile to something like:

```python
CommLayout(
    slot_embed: Tensor[N, d_slot],
    kv_group_id: Tensor[N],
    num_kv_groups: int,
)
```

Recommended default grouping:

- derive coarse K/V sharing regions from the anatomy shape automatically
- in 2D: coarse rectangular tiles
- in 3D: coarse rectangular blocks

## Input and Output Attachments

Ports are also separate from anatomy.
They are static cell subsets attached after anatomy construction.

### Input ports

External inputs are injected into designated input-port cell sets.

Examples:

- left edge band in 2D
- one face in 3D

### Output ports

Readout heads pool from designated output-port cell sets.

Examples:

- right edge band in 2D
- opposite face in 3D

### Separation

Ports should be represented in a separate `AttachmentLayout`, not folded into anatomy.

## Fabric API

The API should support both minimal and advanced usage.

### Minimal API

```python
spec = init_fabric(
    width=64,
    height=64,
    hidden_size=8,
)
fabric = build_fabric(spec)
```

### Runtime-controlled `k`

`k` must be a runtime input, not only a construction-time constant:

```python
outputs, state = fabric(inputs=inputs, state=state, k=4)
```

Supported forms:

- `k: int`
- `k: Tensor[B]`
- `k: Tensor[B, T]`

Internally, `B x T` is flattened to `BT`, and `k` is applied row-wise without introducing loops over `BT`.

### Advanced API

Advanced use may override:

- anatomy builder
- cell family mix
- K/V sharing region shape
- port placement
- local radius
- patch-edge count
- delay settings
- `k_max`
- `default_k`

## Auto Defaults

Initialization should have strong defaults so the minimal API is usable immediately.

Recommended defaults:

- `depth = 1`
- `anatomy = "grid_2d"`
- `hidden_size = 8`
- `d_public = hidden_size`
- `d_msg = hidden_size`
- `d_slot = 2 * hidden_size`
- `num_heads = 1` for `hidden_size <= 4`, else `2`
- `head_dim = 4`
- one-family default:
  - `{"tiny_gru": 1.0}`
- two-family default:
  - `{"tiny_gru_a": 0.7, "tiny_gru_b": 0.3}`
- `local_radius = 1.5`
- `patch_edges_per_cell = 1`
- `wrap = True`
- default input port:
  - left boundary band
- default output ports:
  - action/value on right boundary band
- `k_max = 8`
- `default_k = 4`

The advanced config should still allow full override, but the minimal constructor should not force dozens of arguments.

### Reference sample experiment defaults

For the first real standalone fabric experiment in the evaluation harness, use:

- two families:
  - `sLSTM`
  - `AxonCell`
- hidden size:
  - `8`
- runtime-controlled `k`
- `grid_2d` anatomy first

The family ratio remains configurable, but the sample experiment should use those two family types.

## Static Construction Algorithm

### 1. Build lattice coordinates

For `grid_2d`:

- enumerate `(x, y)` over `width x height`

For `grid_3d`:

- enumerate `(x, y, z)` over `width x height x depth`

### 2. Arrange cells on the lattice

Assign each cell a family/layout id according to the requested composition ratio.

Requirements:

- every lattice site is a real cell
- family placement should respect the requested ratio
- placement should be deterministic under a seed

### 3. Build initial sparse mask

For each receiver cell:

- find local neighbors by geometry
- optionally add sparse patch edges
- optionally derive delays from geometric distance

Store the result as sparse neighbor tables, not as a dense boolean matrix.

### 4. Derive communication groups

From the anatomy shape, derive coarse K/V sharing regions:

- 2D: tiles
- 3D: blocks

These groups are not anatomy, but should be built deterministically from it by default.

### 5. Build ports

Choose input and output port cell sets from boundary regions.

## Runtime Tensor Layout

Flatten `B x T` to `BT` immediately.

Canonical runtime tensors:

- `Y_prev: [BT, N, h]`
- `Y_next: [BT, N, h]`
- `Z_prev: [BT, N, d_public]`
- `X_msg: [BT, N, d_msg]`

Static tensors:

- `slot_embed: [N, d_slot]`
- `kv_group_id: [N]`
- `neighbor_idx: [N, M]`
- `neighbor_valid: [N, M]`
- `edge_type: [N, M]`
- `edge_delay: [N, M] | None`

## Communication Step

At a fixed thinking step `s`:

1. project `Y_prev -> Z_prev`
2. compute receiver queries from slot embeddings
3. compute sender keys and values from `Z_prev`
4. gather neighbor keys and values using `neighbor_idx`
5. apply:
   - invalid-neighbor masking
   - optional delay gating using `edge_delay` and current step `s`
6. softmax over the local neighbor axis
7. aggregate messages into `X_msg`

The communication layer should support:

- local geometric edges
- sparse patch edges
- optional delay-gated activation

The communication layer should not support in v1:

- dense all-to-all attention
- learned rewiring
- per-cell projection matrices

## Tiny Cell Update

Because cells are tiny and the design prioritizes cell-axis parallelism, the two families should use the same external
equation shape.

Recommended v1 design:

- one tiny recurrent template
- two parameter banks max
- per-cell family selection by `cell_layout[N]`

That allows one batched update over all cells, instead of a Python loop over families.

Required sample-experiment compatibility:

- the runtime must also support a two-family reference experiment using existing Cortex `sLSTM` and `AxonCell`
- if those two families cannot share one exact update equation, a constant-size dispatch over the two family types is acceptable
- each dispatched family update must remain batched over `B*T` and all cells assigned to that family
- there must still be no Python loop over `B`, `T`, `B*T`, or `N`

Requirements:

- no per-cell Python dispatch
- no loop over cells
- one tensorized update over `[BT, N, ...]` for the shared-template path, or one tensorized update per family in the
  constant-size two-family dispatch path

## Runtime Algorithm

The runtime should behave like:

```python
flatten B,T -> BT
resolve k_bt
for s in range(k_max):
    active = s < k_bt
    z_prev = public_proj(y_prev)
    msg = sparse_attention(z_prev, anatomy, comm_layout, s)
    msg = inject_inputs_if_needed(msg, s)
    y_next, state_next = tiny_cell_update(msg, y_prev, state_prev)
    y_prev = where(active, y_next, y_prev)
    state_prev = where(active, state_next, state_prev)
read outputs from output ports
```

Important notes:

- the only explicit runtime loop is over `k_max`
- inactive rows are masked, not skipped by a `BT` loop
- all fabric math is parallel over `BT` and `N`

## Readout Path

Readouts should pool from output ports only.

Recommended v1:

- learned attention pooling over each output-port cell set

This yields one readout vector per output head:

- action
- value
- optional WM
- optional SF

These are generic fabric readouts.
Any later General Agent Substrate integration should wrap them instead of redefining the fabric runtime.

## Recommended File Adds

- `packages/cortex/src/cortex/fabric/config.py`
- `packages/cortex/src/cortex/fabric/anatomy.py`
- `packages/cortex/src/cortex/fabric/comm.py`
- `packages/cortex/src/cortex/fabric/ports.py`
- `packages/cortex/src/cortex/fabric/runtime.py`
- `packages/cortex/src/cortex/fabric/families.py`
- `packages/cortex/src/cortex/fabric/readout.py`
- `packages/cortex/tests/test_fabric_anatomy.py`
- `packages/cortex/tests/test_fabric_runtime.py`
- `packages/cortex/tests/test_fabric_vmap_parity.py`

## Delivery Order

### 1. Anatomy builders

Implement:

- `grid_2d`
- `grid_3d`
- sparse neighbor-table construction
- optional delays

Acceptance:

- hand-built small examples produce the expected neighbors

### 2. Defaults-first API

Implement:

- minimal `init_fabric(...)`
- advanced overrides
- runtime-controlled `k`

Acceptance:

- a minimal `width + height + hidden_size` call works

### 3. Communication layer

Implement:

- global `W_Q`
- group-shared `W_K`
- group-shared `W_V`
- sparse neighbor attention

Acceptance:

- sparse attention matches a dense reference on tiny fabrics

### 4. Tiny cell runtime

Implement:

- vectorized update over `[BT, N, ...]`
- two-family max parameter banking
- no `BT` loops

Acceptance:

- grouped or banked implementation matches a simple reference loop

### 5. Ports and readouts

Implement:

- default boundary ports
- input injection
- output pooling

Acceptance:

- only designated port cells are affected or read

### 6. Standalone smoke usage

Implement:

- a synthetic end-to-end example using the fabric without General Agent Substrate

Acceptance:

- users can run a small standalone fabric forward pass with controlled `k`

### 7. Evaluation-harness training validation

Implement:

- one registered fabric stack or fabric-backed model in `packages/cortex/evaluations`
- a reference sample experiment using:
  - `sLSTM`
  - `AxonCell`
- training runs on the existing evaluation tasks

Acceptance:

- the fabric stack can be trained with `packages/cortex/evaluations/run.py`
- training runs end to end on the tasks already present in `packages/cortex/evaluations`
- the model reaches non-trivial performance above chance on those tasks

## Test Plan

Required tests:

- anatomy builders produce correct 2D and 3D coordinates
- sparse local mask matches expected neighbors on small examples
- patch edges and delays are applied correctly
- runtime has no Python loop over `BT`
- `k` works as:
  - scalar
  - `[B]`
  - `[B, T]`
- sparse attention matches a dense reference on tiny fabrics
- tiny cell update matches a reference implementation
- port injection affects only input-port cells
- output pooling reads only output-port cells
- reset behavior works row-wise under flattened `BT`

Final validation:

- register a standalone fabric-based stack in `packages/cortex/evaluations/stacks.py`
- use `sLSTM` and `AxonCell` as the two family types for the reference experiment
- train on the tasks already supported by the evaluation harness:
  - delayed recall
  - majority
  - dyck
- successful approach means the training harness runs end to end and the fabric stack learns those tasks to above-chance
  performance
