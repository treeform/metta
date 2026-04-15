---
name: cg.submit
description: Use when submitting a scripted or trained policy to a CoGames tournament via `cogames upload`
---

# CoGames Submit

Submit a scripted or trained policy to a CoGames tournament.

**Announce at start:** "Submitting policy to the CoGames tournament. Let me verify it works first."

## The Process

```dot
digraph submit {
  rankdir=TB; node [shape=box];
  detect [label="Step 1: Detect policy"];
  confirm [label="Step 2: Confirm with user"];
  verify [label="Step 3: /cg.play verification"];
  upload [label="Step 4: cogames upload"];
  link [label="Step 5: Show Observatory link"];
  detect -> confirm -> verify -> upload -> link;
  verify -> verify [label="fails → fix first"];
}
```

## Step 1: Detect Policy

Determine the policy from args or the current branch/working directory.

Run `uv run cogames policies` to list available short names. Default to `nlanky` if the branch touches nlanky files.

Derive defaults:

- **name**: `<git-username>.<short_name>` (e.g., `daveey.nlanky`)
- **season**: `beta-cvc` (the main active season; run `uv run cogames seasons` to list)

## Step 2: Confirm with User

Use AskUserQuestion to confirm/adjust:

- **Submission name** (default: `<user>.<policy>`)
- **Season** (default: `beta-cvc`, options from `cogames seasons`)

## Step 3: Verify with /cg.play

Run a headless play test for 1000 steps to verify the policy loads and runs well:

```bash
uv run cogames play --mission cogsguard_machina_1.basic \
  --policy "metta://policy/<short_name>" --render=none --steps=1000
```

If this fails, stop and fix before uploading.

After it completes, report the Episode Stats table (gear, reward) to the user.

## Step 4: Upload

Run from the Metta repo root so include paths and setup scripts resolve consistently.

For scripted policies, `--include-files` and `--setup-script` should point at the package that actually defines the policy. The example below uses `cogames-agents`, but the general rule is to keep those paths repo-root relative and matched to the policy implementation:

```bash
uv run cogames upload \
  -p "class=<full_class_path>" \
  -n "<name>" \
  --season <season> \
  --include-files cogames-agents/src/cogames_agents \
  --setup-script cogames-agents/setup_script.py
```

Example:

```bash
uv run cogames upload \
  -p "class=cogames_agents.policy.nim_agents.agents.NlankyAgentsMultiPolicy" \
  -n "daveey.nlanky" \
  --season beta-cvc \
  --include-files cogames-agents/src/cogames_agents \
  --setup-script cogames-agents/setup_script.py
```

For **trained checkpoints**, do not upload the raw checkpoint directory. Build a submission bundle first so the tournament runner gets the policy weights, runtime imports, and setup script together:

```bash
uv run cogames create-bundle \
  -p "./train_dir/<run>/checkpoints/<checkpoint-dir>" \
  -o /tmp/<name>.zip \
  -f agent \
  -f packages/cortex/pyproject.toml \
  -f packages/cortex/src \
  --setup-script cogames-agents/trained_setup_script.py

uv run cogames upload \
  -p "file:///tmp/<name>.zip" \
  -n "<name>" \
  --season <season> \
  --dry-run

uv run cogames upload \
  -p "file:///tmp/<name>.zip" \
  -n "<name>" \
  --season <season>
```

Canonical guide for metta-trained checkpoints: `agent/COGAMES_SUBMISSION.md`

Common pitfall: `cogames upload -p file://.../checkpoints/...` fails for trained runs because the raw checkpoint does not include the runtime code the policy imports.

Common pitfall: `cogames create-bundle` and `cogames upload --include-files/--setup-script` resolve paths relative to the current working directory. In the Metta repo, describe and run these commands from repo root unless you are intentionally using a different cwd.

## Step 5: Show Observatory Link

After upload succeeds, extract the version UUID so you can link directly to the policy page:

```bash
uv run cogames submissions --season <season> --policy <name> --json 2>/dev/null \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print(d[0]['policy']['id'])"
```

The first entry in the JSON array is the most recent submission. Use its `policy.id` to construct the URL.

Show:

```
Policy page:  https://softmax.com/observatory/profile?policyVersionId=<version-uuid>
Check status: uv run cogames submissions --season <season>
Leaderboard:  uv run cogames leaderboard --season <season>
```

## Quick Reference

| Field         | Default                   | Override               |
| ------------- | ------------------------- | ---------------------- |
| Name          | `<git-user>.<policy>`     | User chooses           |
| Season        | active tournament season  | From `cogames seasons` |
| Working dir   | repo root                 | Use a different cwd only intentionally |
| Include-files | repo-root relative paths for the policy package | Explicit path |
| Setup script  | repo-root relative path for that package        | Explicit path |

## Integration

**Uses:** `cg.play` (pre-upload verification) **Pairs with:** `tr.cogames-command`, `cg.policy-dashboard`
