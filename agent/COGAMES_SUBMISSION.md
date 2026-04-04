# Submitting Metta-Trained Policies to CoGames

Trained checkpoints use `CheckpointPolicy` from the `agent/` package, which isn't installed in the isolated venv by
default. Build the submission bundle explicitly from the repo root, then upload that bundle. `cogames upload` should
not guess the runtime files for you.

Step 1: build the bundle explicitly.

```bash
# From the repo root:
uv run cogames create-bundle \
  -p ./train_dir/<run>/checkpoints/<run>:<version> \
  --include-files agent \
  --include-files packages/cortex \
  --setup-script cogames-agents/trained_setup_script.py \
  -o submission.zip
```

Step 2: upload the bundle you just created.

```bash
uv run cogames upload \
  -p ./submission.zip \
  -n <submission-name> \
  --dry-run
```

Example:

```bash
uv run cogames create-bundle \
  -p ./train_dir/my_run/checkpoints/my_run:v30 \
  --include-files agent \
  --include-files packages/cortex \
  --setup-script cogames-agents/trained_setup_script.py \
  -o my-trained-policy.zip

uv run cogames upload \
  -p ./my-trained-policy.zip \
  -n my-trained-policy \
  --dry-run
```

The `trained_setup_script.py` installs `packages/cortex` (the `cortexcore` library) and the `agent/` package (which
brings `pufferlib-core` and `einops`) along with additional dependencies (`torchrl`, `safetensors`, `optree`). `torch`
and `pufferlib-core` are already present in the isolated venv from mettagrid.
