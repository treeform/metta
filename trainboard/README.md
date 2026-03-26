# Trainingboard

`trainboard/` is a local package for one job: show and rank training-loop improvement ideas on a wall-screen board.

It combines:

- a local API server (`backend`)
- a local dashboard (`frontend`)
- Asana ingestion + normalization (`ingest`)
- LLM-based task scoring cache (`data/task_llm_scores.ndjson`)

## What The Board Shows

Training opportunities are scored on 12 metrics:

- Impact (6): experience parallelism, experience quality, loss parallelism, loss signal quality, parameter parallelism,
  hyperparameter quality
- Execution (6): simplicity, time to implement, failure likelihood, dependency load, measurement speed, reversibility

Top Bets is the global top-15 list, split into:

- `Now` (ranks 1-5)
- `Next` (ranks 6-10)
- `Later` (ranks 11-15)

Board mode also shows:

- Training pipeline health: running now, 7d starts (lower-bound), 7d crash rate, stale-running count
- Pipeline assessments: direct status for concurrency, search-space coverage, and meaningful-result cadence
- Canonical training pipeline baseline (code-backed): cogsguard defaults, losses, launch reliability posture, and
  multi-policy support evidence
- Search-space coverage: family concentration and entropy over recent run-name families
- Meaningful-result cadence: primary quality metric, coverage, and meaningful event rate
- Paper-to-repo-to-metta funnel: stage counts + conversion rates

## Scoring Model (Important)

LLM scores are the canonical source of truth.

- Dashboard axis panels use cached LLM scores only.
- Top Bets ranking uses cached LLM scores only.
- Tasks without LLM scores are excluded from LLM-only ranking.

If no LLM cache exists yet, board rankings will be empty until you generate scores.

## Quickstart

From repo root (fastest for daily use):

```bash
metta trainingboard
```

This starts the board server on `127.0.0.1:8877`.

Direct package mode:

```bash
cd trainboard
uv sync
uv run trainingboard serve --host 127.0.0.1 --port 8877
```

Open `http://127.0.0.1:8877`.

### Live W&B pipeline metrics

Pipeline health attempts live W&B state sampling by default.

```bash
export TRAININGBOARD_WANDB_ENTITY=metta-research   # optional
export TRAININGBOARD_WANDB_PROJECT=metta           # optional
export TRAININGBOARD_WANDB_STATE_LIMIT=30          # optional, min 10 max 1000
```

To force-disable live metrics:

```bash
export TRAININGBOARD_ENABLE_WANDB_METRICS=0
```

When unavailable, board mode still renders and shows explicit assessment/audit status.

## Typical Workflow

1. Ingest tasks from Asana

```bash
cd trainboard
ASANA_TOKEN=... uv run trainingboard ingest-asana --project-gid <ASANA_PROJECT_GID> --story-workers 12
```

Or from a specific Asana list:

```bash
ASANA_TOKEN=... uv run trainingboard ingest-asana \
  --source-url "https://app.asana.com/1/<workspace>/project/<project_gid>/list/<section_gid>" \
  --story-workers 12
```

2. Generate/refresh LLM scores in batches

```bash
OPENAI_API_KEY=... uv run trainingboard rank-tasks --llm --llm-task-limit 50 --llm-task-offset 0 --limit 50
OPENAI_API_KEY=... uv run trainingboard rank-tasks --llm --llm-task-limit 50 --llm-task-offset 50 --limit 50
```

3. Launch the board and verify coverage

The header shows `scoring: LLM only (x/y)`.

## CLI Commands

- `trainingboard serve`
  - run local board server
- `trainingboard ingest-asana`
  - fetch + normalize Asana tasks/stories into NDJSON cache
- `trainingboard snapshot`
  - print dashboard JSON payload
- `trainingboard rank-tasks`
  - print ranked task JSON (12 metrics + aggregate scores)

`rank-tasks` behavior:

- always loads cached LLM scores for output ranking
- defaults to LLM-only ranking (`require_llm_scores=True`)
- with `--llm`, it refreshes cache entries via OpenAI first, then ranks from cache

## Cache Files

- Normalized state cache: `~/.trainingboard/cache/asana_research_cache.ndjson`
- Normalized repo cache (committed): `trainboard/data/asana_research_cache.ndjson`
- LLM state cache: `~/.trainingboard/cache/task_llm_scores.ndjson`
- LLM repo cache (committed): `trainboard/data/task_llm_scores.ndjson`
- Raw ingest cache: `~/.trainingboard/cache/asana_research_raw_cache_<project_gid>_<section_or_all>.json`

When serving/ranking, trainingboard prefers the newer of repo vs state caches.

## Wall-Screen Notes

- Board mode is default.
- Auto-refresh is every 45 seconds.
- Header includes a compact legend for the 12 metric abbreviations.

## Feed Export to Google Docs

`trainboard/scripts/export-feed-to-gdoc.py` reads feed items from S3 and writes a human-readable report to a Google
Doc. Designed to run on the cogent EC2 instance (on-demand via Asana or manually).

### Required secrets (AWS Secrets Manager)

| Env var | Secret ID |
| ------- | --------- |
| `GOOGLE_TRAINBOARD_DOCS_SERVICE_ACCOUNT_JSON` | `google/trainboard-docs-service-account-json` |
| `GOOGLE_TRAINBOARD_DOC_ID` | `google/trainboard-doc-id` |

The script fetches these from Secrets Manager automatically if not already in the environment.

### Required IAM permissions

The cogent role needs `s3:ListBucket` (prefix-scoped to `trainboard/feed/*`) and `s3:GetObject` on
`observatory-private/trainboard/feed/*`. These are defined in `devops/tf/sandbox/cogent.tf`. If the bucket is
cross-account, the bucket policy must also grant these actions to `arn:aws:iam::015142856185:role/cogent-role`.

### Usage

```bash
cd /home/ubuntu/metta
uv run ./trainboard/scripts/export-feed-to-gdoc.py

# Dry run (prints report to stdout, skips Google Doc write)
uv run ./trainboard/scripts/export-feed-to-gdoc.py --dry-run

# Overrides
uv run ./trainboard/scripts/export-feed-to-gdoc.py --bucket observatory-private --prefix trainboard/ --max-posts 50
```

### Triggering via Asana

Create a task, assign it to the Cogent user (`cogents@softmax.com`), and set the description to instruct the agent to
run the export script. The poller picks it up within one minute.

## Helper Scripts

- `trainboard/scripts/ingest_asana_project.sh` — wrapper around `trainingboard ingest-asana`
- `trainboard/scripts/export-feed-to-gdoc.py` — feed export to Google Docs (see above)
