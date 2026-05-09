# AGENTS.md — app_backend

## Shared Database (Prisma + Alembic)

Prisma (`web/softmax.com/prisma/schema.prisma`) and Alembic (`app_backend/alembic/`) run migrations on the **same
PostgreSQL database** into separate tables. When a new model is added to the Prisma schema, its table name **must** be
added to the `PRISMA_TABLES` exclusion set in `app_backend/alembic/env.py`. Otherwise Alembic autogenerate will try to
drop that table.

## OpenAPI

If you change backend OpenAPI schema, run:

```bash
metta dev generate-api-types
metta pytest app_backend/tests/test_openapi_staleness.py
```
