# Submitting Metta-Trained Policies to CoGames

Metta checkpoints use `metta.agent.policy.CheckpointPolicy`, which depends on runtime code from this repo in addition to
the saved weights. Build the portable submission bundle explicitly from the repo root, then upload and submit that
bundle. `cogames upload` should not guess the runtime files for you.

Canonical flow:

```bash
# From the repo root:
uv run cogames create-bundle \
  -p ./train_dir/<run>/checkpoints:latest \
  -o ./submission.zip \
  -f agent \
  -f packages/cortex/pyproject.toml \
  -f packages/cortex/src \
  --setup-script cogames-agents/trained_setup_script.py

uv run cogames upload -p ./submission.zip -n <submission-name> --dry-run
uv run cogames upload -p ./submission.zip -n <submission-name> --no-submit
uv run cogames submit <submission-name> --season beta-cogsguard
```

The required extras are:

- `agent/`
- `packages/cortex/pyproject.toml`
- `packages/cortex/src`
- `cogames-agents/trained_setup_script.py`

Common pitfall: uploading a raw checkpoint directory or a zip made from just that directory. The weights bundle alone is
not enough; the policy code it imports must be bundled too.

The setup script installs `cortexcore` and the `agent/` package, plus the additional Python dependencies those imports
need in the isolated evaluation environment.
