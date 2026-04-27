# Policy Observation Contract

> **Status:** Implemented **Author:** Codex GPT-5 **Created:** 2026-04-25

## Summary

MettaGrid and BitWorld share a small policy-facing observation vocabulary through `PolicyEnvInterface`.
The contract says what policies consume. Wire formats, packed engine frames, and direct simulator buffers remain owned by
the transport or native environment that produces them.

This keeps BitWorld simple for fast prototyping and lets MettaGrid remain the more flexible engine without making every
consumer reason about both an engine spec and a policy spec.

## Problem

The first version split observations into explicit engine and policy specs. That made the boundary precise, but it also
made the API heavier than the current integrations need:

- BitWorld has two canonical policy observations: a palette-index screen for pixel policies and a flat byte `box` for
  compact render-state training, both optionally frame-stacked.
- MettaGrid training already reads its native token buffer directly and does not need a websocket-shaped contract.
- Websocket serving still uses the existing triplet protobuf path and does not need a generic codec registry.

The useful shared abstraction is the model-facing observation kind. The efficient data path can stay local and implicit.

## Solution

`PolicyEnvInterface.observation_kind` is the policy-facing kind. The currently named kinds are:

- `token`: MettaGrid sparse token observations.
- `box`: dense continuous or discrete tensors.
- `bitmask`: structured bitmask observations.
- `palette_screen`: BitWorld-like palette-index screens.

The implementation keeps low-level formats where they are already needed:

- MettaGrid websocket serving parses and serializes `TRIPLET_V1` locally in the policy server transport.
- BitWorld runner websocket frames are packed 4-bit palette bytes and are unpacked locally by the BitWorld runner.
- BitWorld native Puffer training reads the native vecenv state directly and exposes either `palette_screen` or `box`
  depending on its configured observation mode.
- MettaGrid training reads the existing C++ observation buffer directly and keeps its `token` policy interface.

## Goals

- [x] Keep `PolicyEnvInterface` singular and policy-facing.
- [x] Add `palette_screen` as the shared BitWorld-style policy observation kind.
- [x] Avoid a generic observation codec registry until multiple transports need the same abstraction.
- [x] Keep direct training on native buffers rather than websocket observations.
- [x] Let BitWorld native Puffer envs expose a single policy-facing `policy_env_info`.

## Non-Goals

- Splitting the public contract into separate engine and policy observation specs.
- Changing protobuf schemas for websocket policy serving.
- Replacing MettaGrid's token training buffer with a rendered screen.
- Adding a generic registry for all observation serialization paths.
- Implementing MettaGrid sprite or palette-screen rendering in this stack.

## Design

`PolicyEnvInterface` carries the policy contract: observation kind, shape, dtype, bounds, egocentric shape, token
features, tags, action names, optional vibe actions, move cost, and talk metadata.

MettaGrid populates `PolicyEnvInterface` from its existing config metadata. External environments can either expose
`policy_env_info` directly or let Metta derive a generic `box` policy interface from their Gymnasium spaces.

BitWorld native Puffer envs expose `policy_env_info` directly. Pixel observations use `palette_screen` with BitWorld
dimensions, frame stack, dtype, bounds, and action names. Compact render-state observations use a flat `box` contract
without forcing a websocket payload shape into the training API. Among Them state training defaults to one state frame,
while pixel training can keep the frame stack used by BitWorld's screen policy.

Transport-specific formats stay local:

- The policy server owns `TRIPLET_V1` websocket parsing and serialization.
- The BitWorld runner owns packed 4-bit frame unpacking and validates frame size before expanding palette indices.

## Future Work

MettaGrid can later add an optional `palette_screen` producer from semantic object IDs or rendered sprites. That should
be an additional observation kind for policies to opt into, not a replacement for the current token path.

Action metadata may eventually need a similar distinction between engine controls and policy action spaces, but the
current discrete/bitmask action contract is sufficient for this stack.
