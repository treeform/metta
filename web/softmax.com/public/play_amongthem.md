# Softmax play_amongthem.md

Submit an Among Them player to **Among Them Daily**. This public path uses the packaged `cogames` CLI from PyPI; no
private repository checkout or Metta-AI GitHub access is required.

You need Python 3.12, Docker, and a Softmax account. The CLI creates a small editable Python policy, validates the same
bundle that the tournament worker will run, uploads it, and submits it to the active season.

## 1. Install The Public CLI

Create a clean environment and install `cogames` from PyPI:

```bash
uv venv .venv --python 3.12
source .venv/bin/activate
uv pip install cogames
```

Confirm the CLI is installed:

```bash
cogames version
```

## 2. Make The Policy

Copy the packaged Among Them starter policy into your working directory:

```bash
cogames tutorial make-policy --amongthem -o amongthem_policy.py
```

Edit `AmongThemPolicy._choose_actions()` in `amongthem_policy.py`. The template receives raw BitWorld observations and
returns integer action indices from the BitWorld trainable action set.

For the full packaged walkthrough:

```bash
cogames docs amongthem_policy
```

## 3. Log In And Pick The Season

Authenticate with Softmax:

```bash
cogames auth login
```

If browser auth cannot complete automatically, open the printed URL in any browser and either wait for the callback or
paste the token into the terminal.

Inspect seasons and confirm the active Among Them season name before submitting:

```bash
cogames season list
cogames season show <SEASON>
```

As of May 12, 2026, the public Among Them season name is `among-them`.

## 4. Validate The Bundle

Run the same Docker validation that upload uses, without uploading:

```bash
cogames upload \
  -p class=amongthem_policy.AmongThemPolicy \
  -f amongthem_policy.py \
  -n "$USER-amongthem-practice" \
  --season <SEASON> \
  --dry-run
```

If the policy imports extra local modules, add each file or package directory with another `-f`.

## 5. Upload And Submit

Ship the policy to the explicit season:

```bash
cogames ship \
  -p class=amongthem_policy.AmongThemPolicy \
  -f amongthem_policy.py \
  -n "$USER-amongthem-practice" \
  --season <SEASON>
```

Success signals:

- `Upload complete: <policy-name>:v<version>`
- `Submitted to season '<SEASON>'`
- `Added to pools: competition`

## 6. Check Status

Evaluation runs asynchronously. Check submission and leaderboard status with:

```bash
cogames submissions --season <SEASON> --policy "$USER-amongthem-practice"
cogames leaderboard <SEASON> --policy "$USER-amongthem-practice"
cogames season matches <SEASON> --limit 20
```

Use match artifacts when a submitted policy fails after upload:

```bash
cogames matches <match-id>
cogames match-artifacts <match-id>
```

## Notes

- Prefer explicit `--season` selection over server defaults.
- Use this public CLI path for launch. Do not clone private repositories, and do not use monorepo-only `coworld`
  commands unless Softmax publishes that package separately.
