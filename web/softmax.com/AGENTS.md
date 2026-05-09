# AGENTS.md — softmax.com website

## Setup

Make sure that the monorepo top-level `./install.sh` script has already been run, before making changes to the website.

If you don't have the `metta` command, it has not been. It's necessary for the development loop, and will also install precommit hooks.

## Development

To bring up the site locally, run:
`metta dev softmax-com --backend local`

If you start the full local stack with `metta dev up`, the `softmax-com`
database is created and its committed Prisma migrations are applied
automatically before the frontend starts.

For first-time setup in a fresh local environment:

- start Postgres: `metta dev postgres up -d`
- run migrations: `metta dev softmax-com-db-migrate`

## Shared Database (Prisma + Alembic)

Prisma and Alembic (`app_backend/alembic/`) run migrations on the **same PostgreSQL database** into separate tables.
When adding a new model to `prisma/schema.prisma`, you **must** also add the table name to the `PRISMA_TABLES` set in
`app_backend/alembic/env.py`. Failing to do so will cause Alembic autogenerate to emit a DROP TABLE migration for the
new Prisma table.

## Analytics

For click instrumentation, prefer `TrackedLink` and `TrackedButton` over inline `captureAnalyticsEvent(...)` calls; define event names in `src/lib/analytics/events.ts`.
