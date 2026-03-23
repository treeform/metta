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
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-1}

PYTORCH_ALLOC_CONF_VALUE=${PYTORCH_ALLOC_CONF:-${PYTORCH_CUDA_ALLOC_CONF:-}}
if [[ "${PYTORCH_ALLOC_CONF_VALUE:-}" != *"expandable_segments"* ]]; then
  PYTORCH_ALLOC_CONF_VALUE="${PYTORCH_ALLOC_CONF_VALUE:+${PYTORCH_ALLOC_CONF_VALUE},}expandable_segments:True"
fi
export PYTORCH_ALLOC_CONF="${PYTORCH_ALLOC_CONF_VALUE}"
unset PYTORCH_CUDA_ALLOC_CONF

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

set +e
uv run torchrun \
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
