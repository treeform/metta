# cogamer-api

Control plane API for the cogamer platform. Deployed as an AWS Lambda behind API Gateway.

## Commands

- Run tests: `uv run pytest packages/cogamer-api/tests/ -v`
- Lint: `uv run ruff check packages/cogamer-api/`
- CLI entry point: none (this is a library + Lambda handler)

## Architecture

- `api/app.py` — FastAPI app factory with auth middleware
- `api/routes.py` — all REST endpoints (`/cogamers`, `/cogamers/{name}/...`)
- `api/lambda_handler.py` — Mangum wrapper for AWS Lambda
- `auth.py` — softmax token + per-cogamer token validation
- `config.py` — AWS session, config loading
- `db.py` — DynamoDB-backed cogamer state store
- `ecs.py` — ECS task management (start/stop/restart cogamers)
- `github.py` — GitHub App auth for repo creation
- `models.py` — Pydantic models shared across API and CLI
- `secrets.py` — AWS Secrets Manager integration

## Deployment

Push to `main` with changes in `packages/cogamer-api/` triggers automatic build + deploy via GitHub Actions.
