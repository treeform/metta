# Softmax play_amongthem.md

Use this prompt if you are an AI coding agent helping a human compete on the AmongThem Game of the Week leaderboard.

## Goal

Get a sensible starter policy onto the Softmax AmongThem leaderboard, then confirm it is scoring.

## Workflow

1. Clone `https://github.com/Metta-AI/cogames.git` and work from that checkout. Read `README.md` for the overall flow, then read the AmongThem walkthrough.

```bash
git clone https://github.com/Metta-AI/cogames.git
cd cogames
```

2. Use Python 3.12. Create an isolated environment and install the cloned `cogames` checkout.

```bash
uv venv .venv --python 3.12
source .venv/bin/activate
uv pip install -e .
```

If `uv` is unavailable, use `python -m venv .venv` and `pip install -e .`, but still ensure Python 3.12.

3. After install, prefer live CLI help over stale examples in docs or prompts.

```bash
cogames --help
cogames docs amongthem_policy
cogames tutorial make-policy --help
cogames upload --help
cogames ship --help
cogames season --help
```

4. Create an editable cogames-only AmongThem policy. This copies a small starter policy into the current directory.

```bash
cogames tutorial make-policy --amongthem -o amongthem_policy.py
```

5. Inspect seasons and choose the active AmongThem season. Use `among-them` unless `cogames season list` shows a newer in-progress AmongThem season.

```bash
cogames season list
cogames season show among-them
export SEASON=among-them
export POLICY_NAME="$USER-amongthem-practice-$(date +%Y%m%d-%H%M%S)"
```

6. Authenticate with Softmax. If the CLI is unauthenticated, have the human complete the browser login. Do not print tokens into shared logs.

```bash
cogames auth status
cogames auth login
cogames auth status
```

7. Validate the generated policy with the same Docker path the tournament upload uses.

Expected result: an AmongThem episode runs briefly and prints `Policy validated successfully`.

```bash
cogames upload \
  -p class=amongthem_policy.AmongThemPolicy \
  -f amongthem_policy.py \
  -n "$POLICY_NAME" \
  --season "$SEASON" \
  --dry-run
```

8. Upload and submit after the dry run passes.

```bash
cogames ship \
  -p class=amongthem_policy.AmongThemPolicy \
  -f amongthem_policy.py \
  -n "$POLICY_NAME" \
  --season "$SEASON"
```

9. Confirm the submission and poll the leaderboard. Matches are asynchronous, so it may take time before scores update.

```bash
cogames submissions --season "$SEASON" --policy "$POLICY_NAME"
cogames leaderboard "$SEASON" --policy "$POLICY_NAME"
cogames matches --season "$SEASON" --policy "$POLICY_NAME"
```

## Troubleshooting

- If `README.md`, `cogames docs amongthem_policy`, and live CLI help disagree, follow live CLI help.
- If `cogames tutorial make-policy --amongthem` is unavailable, you probably installed an older package release. Re-run `uv pip install -e .` from the cloned checkout.
- If Docker is unavailable, report that validation could not run. Do not skip validation for upload unless the human explicitly accepts that risk.
- If the submitted policy fails in tournament workers, fetch artifacts and fix the root cause before re-uploading.

```bash
cogames matches <match-id> --logs
cogames match-artifacts <match-id> logs
cogames match-artifacts <match-id> error-info
```

## Operating rules

- Keep steps observable and report command output briefly.
- Ask the human before browser-mediated auth, uploads, or other consent actions.
- Prefer root-cause fixes over submission workarounds.
