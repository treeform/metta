#!/bin/bash
set -euo pipefail

NUM_GPUS=${NUM_GPUS:-$(command -v nvidia-smi > /dev/null && nvidia-smi --list-gpus | wc -l || echo 1)}
NUM_NODES=${NUM_NODES:-1}
MASTER_ADDR=${MASTER_ADDR:-localhost}
MASTER_PORT=${MASTER_PORT:-12345}
NODE_INDEX=${NODE_INDEX:-0}

echo "[CONFIG] Training configuration:"
echo "  - GPUs: $NUM_GPUS"
echo "  - Nodes: $NUM_NODES"
echo "  - Master address: $MASTER_ADDR"
echo "  - Master port: $MASTER_PORT"
echo "  - Node index: $NODE_INDEX"
echo "  - Arguments: $*"

export PYTHONUNBUFFERED=1
export PATH="${HOME}/.local/bin:${PATH}"
export PYTHONPATH=${PYTHONPATH:-}:$(pwd)
export PYTHONOPTIMIZE=1
export WANDB_DIR="./wandb"
export DATA_DIR=${DATA_DIR:-./train_dir}
if [[ "${PYTORCH_CUDA_ALLOC_CONF:-}" != *"expandable_segments"* ]]; then
  export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:+${PYTORCH_CUDA_ALLOC_CONF},}expandable_segments:True"
fi
if [[ "${TORCH_CUDA_ARCH_LIST:-}" == "" ]]; then
  detected_cuda_archs=""
  if command -v nvidia-smi > /dev/null 2>&1; then
    detected_cuda_archs="$({
      nvidia-smi --query-gpu=compute_cap --format=csv,noheader,nounits 2> /dev/null \
        | awk 'NF { print $1 }' \
        | sort -u \
        | tr '\n' ';' \
        | sed 's/;$//'
    })"
  fi

  if [[ -n "$detected_cuda_archs" ]] && [[ "$detected_cuda_archs" =~ ^[0-9]+(\.[0-9]+)?(;[0-9]+(\.[0-9]+)?)*$ ]]; then
    export TORCH_CUDA_ARCH_LIST="$detected_cuda_archs"
    echo "[CONFIG] TORCH_CUDA_ARCH_LIST auto-detected: $TORCH_CUDA_ARCH_LIST"
  else
    unset TORCH_CUDA_ARCH_LIST
    echo "[CONFIG] TORCH_CUDA_ARCH_LIST detection failed; relying on PyTorch default"
  fi
fi

echo "[INFO] Starting training..."

# Start Datadog agent if configured (must be in run phase, not setup, due to SkyPilot subprocess cleanup)
if [[ -n "${METTA_DD_LOG_FILE:-}" ]]; then
  uv run metta install datadog-agent --non-interactive --profile=softmax-docker || true
fi

# The PyPI pufferlib-core wheel is CPU-only; rebuild from source with CUDA support
# when requested or when CUDA is available to the current Python runtime.
# --no-build-isolation: let the build see the venv's torch.
detect_torch_cuda() {
  uv run python - << 'PY'
import torch
print("1" if torch.cuda.is_available() else "0")
PY
}

if command -v nvcc > /dev/null 2>&1; then
  echo "Python dependencies installed"
  if [[ "${PUFFERLIB_BUILD_CUDA:-}" == "1" ]]; then
    PUFFERLIB_BUILD_CUDA=1 uv pip install --no-build-isolation --editable packages/pufferlib-core --no-deps
  else
    if [[ "$(detect_torch_cuda)" == "1" ]]; then
      # Keep current behavior when CUDA is visible to torch.
      uv pip install --no-build-isolation --editable packages/pufferlib-core --no-deps
    else
      # Fall back to CPU-only extension build to avoid CUDA arch probing failures
      # when torch cannot see CUDA even though nvcc is present.
      PUFFERLIB_DISABLE_CUDA=1 uv pip install --no-build-isolation --editable packages/pufferlib-core --no-deps
    fi
  fi
fi

# Ensure an explicit "no CUDA build" override does not keep the variable set for later steps.
if [[ "${PUFFERLIB_DISABLE_CUDA:-}" == "1" ]]; then
  unset PUFFERLIB_DISABLE_CUDA
fi

set +e
uv run --no-sync torchrun \
  --nnodes=$NUM_NODES \
  --nproc-per-node=$NUM_GPUS \
  --master-addr=$MASTER_ADDR \
  --master-port=$MASTER_PORT \
  --node-rank=$NODE_INDEX \
  tools/run.py \
  "$@" 2>&1 | tee -a "${METTA_DD_LOG_FILE:-/dev/null}"
EXIT_CODE=${PIPESTATUS[0]}
set -e

if [[ $EXIT_CODE -eq 0 ]]; then
  echo "[SUCCESS] Training completed successfully"
else
  echo "[ERROR] Training failed with exit code $EXIT_CODE" >&2
fi
exit "$EXIT_CODE"
