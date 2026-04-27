---
name: cg.submit
description: Use when submitting a scripted or trained policy to a CoGames tournament via `cogames upload`
---

# CoGames Submit

Submit a scripted or trained policy to a CoGames tournament after proving it loads.

**Announce at start:** "Submitting policy to the CoGames tournament. Let me verify it works first."

## Workflow

1. Detect the policy from args, branch, or repo contents. Use `uv run cogames policies` when unsure.
2. Choose submission name `<git-user>.<policy>` and season, defaulting to the active season from
   `uv run cogames season list`.
3. Run a headless play check and fix failures before upload.
4. Upload from the Metta repo root so include paths and setup scripts resolve.
5. Fetch the latest policy version id and report Observatory links.

## Verify

```bash
uv run cogames play --mission cogsguard_machina_1.basic \
  --policy "metta://policy/<short_name>" --render=none --steps=1000
```

Report the Episode Stats table after it completes.

## Scripted Policy Upload

```bash
uv run cogames upload \
  -p "class=<full_class_path>" \
  -n "<name>" \
  --season <season> \
  --include-files <repo-root-relative-package-dir> \
  --setup-script <repo-root-relative-setup-script>
```

Keep `--include-files` and `--setup-script` matched to the package that defines the policy.

## Trained Checkpoint Upload

Do not upload a raw checkpoint directory. Build a bundle first so runtime code and setup are included.

```bash
uv run cogames create-bundle \
  -p "./train_dir/<run>/checkpoints/<checkpoint-dir>" \
  -o /tmp/<name>.zip \
  -f agent \
  --setup-script cogames-agents/trained_setup_script.py

uv run cogames upload -p "file:///tmp/<name>.zip" -n "<name>" --season <season> --dry-run
uv run cogames upload -p "file:///tmp/<name>.zip" -n "<name>" --season <season>
```

Canonical guide: `agent/COGAMES_SUBMISSION.md`.

## Links

```bash
uv run cogames submissions --season <season> --policy <name> --json 2>/dev/null \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print(d[0]['policy']['id'])"
```

Report:

```text
Policy page:  https://softmax.com/observatory/profile?policyVersionId=<version-uuid>
Check status: uv run cogames submissions --season <season>
Leaderboard:  uv run cogames leaderboard --season <season>
```

## Integration

- **Uses:** `cg.play`
- **Pairs with:** `tr.cogames-command`
