# Softmax Database Consolidation

> **Status:** Implemented **Author:** Eckhardt Scheffer **Created:** 2026-04-29 **Updated:** 2026-05-10

## Summary

Point the softmax.com Next.js application (Prisma ORM) at the same PostgreSQL instance that app_backend
(SQLAlchemy/Alembic) uses. Both ORMs coexist in a single database, each managing their own tables. A one-off data
migration job copies existing data from the old softmax-com database at deploy time. After this change, a single
PostgreSQL database serves all Softmax applications, local dev provisions one database, and infrastructure is
simplified.

## Problem

The Softmax stack maintains two separate PostgreSQL databases:

1. **softmax-com** (Prisma ORM, Next.js): User identity (`User`, `Account`, `Session`, `VerificationToken`,
   `Authenticator`), machine tokens (`MachineToken`), consent records (`ConsentRecord`), GitHub team membership
   (`GitHubTeamMember`), and the feedback annotation system (`FeedbackSession`, `FeedbackComment`, `FeedbackTextEdit`,
   `FeedbackTextComment`).

2. **metta / Observatory** (SQLAlchemy/Alembic, FastAPI): Policies, policy versions, players, credentials, job requests,
   user settings, episodes, matches, seasons, tournaments, sweeps, assay runs, and games.

Cross-database references are string-based with no FK enforcement. User metadata is resolved at runtime via HTTP calls.
This causes operational complexity (two databases to manage), runtime fragility (cross-service HTTP calls), and
deployment coupling (coordinating secrets and infrastructure across both systems).

## Solution

Consolidate into a single database by repointing Prisma's `DATABASE_URL` to the metta/observatory RDS instance. Prisma
continues to manage auth and frontend tables. Alembic continues to manage observatory tables. The two sets of tables
coexist without conflict (PascalCase vs snake_case naming). A one-off Helm hook job copies data from the old database at
deploy time.

## Goals

- [x] softmax.com Prisma connects to the metta database in all environments (production, preview, local dev).
- [x] All data from softmax-com exists in the metta database after deploy.
- [x] Local dev (`metta dev up`) provisions a single database.
- [x] Alembic autogenerate ignores Prisma-managed tables.
- [x] Old softmax-com RDS remains available for rollback (decommissioned in a follow-up).
- [x] No downtime during cutover.

## Non-Goals

- Migrating Prisma tables to SQLAlchemy (auth stays in Next.js/Prisma).
- Adding FK constraints between Prisma tables and Alembic tables.
- Changing table names or schemas.
- Decommissioning the old RDS in this PR (follow-up work).
- Modifying auth flows (NextAuth stays as-is).

## Design

### Table Name Coexistence

There are zero naming conflicts between the two ORMs:

| Prisma (PascalCase, quoted)                   | Alembic (snake_case)              |
| --------------------------------------------- | --------------------------------- |
| `"User"`, `"Account"`, `"Session"`            | `episodes`, `policies`, `players` |
| `"VerificationToken"`, `"Authenticator"`      | `credentials`, `job_requests`     |
| `"ConsentRecord"`, `"GitHubTeamMember"`       | `user_settings`, `sweeps`         |
| `"FeedbackSession"`, `"FeedbackComment"`      | `assay_runs`, `matches`           |
| `"FeedbackTextEdit"`, `"FeedbackTextComment"` | `seasons`, `tournaments`          |
| `"MachineToken"`, `"_prisma_migrations"`      | `alembic_version`                 |

Both ORMs use their own migration tracking tables (`_prisma_migrations` vs `alembic_version`).

---

### Step 1: Terraform — Rewire DATABASE_URL

**Files:**

- `devops/tf/softmax.com/env.tf`
- `devops/tf/softmax.com/variables.tf`
- `devops/tf/observatory/outputs.tf`

**Changes:**

1. Add a `metta_db_url` variable to the softmax-com Terraform stack, populated from the observatory stack's output via
   Spacelift dependency.
2. Change `local.common_env_vars.DATABASE_URL` from `local.postgres_url` (softmax-com RDS) to `var.metta_db_url`.
3. Keep `db.tf` intact — the old RDS stays alive as a rollback target. Do NOT destroy it.

**Result:** The K8s secret `softmax-com-frontend-secrets` will contain a `DATABASE_URL` pointing at the metta RDS.

---

### Step 2: Temporary Secret for Migration Job

**File:** `devops/tf/softmax.com/secrets.tf` (or inline in env.tf)

Create a K8s secret `softmax-com-old-db-url` containing the old softmax-com connection string. This is consumed only by
the one-off migration job and removed in the follow-up cleanup PR.

---

### Step 3: Helm — Data Migration Job

**New file:** `devops/charts/softmax-com/templates/data-migration-job.yaml`

A Helm pre-upgrade hook that runs after the existing `db-migrate` hook (which runs `prisma migrate deploy`):

```yaml
apiVersion: batch/v1
kind: Job
metadata:
  name: '{{ .Release.Name }}-data-migration'
  annotations:
    helm.sh/hook: pre-upgrade
    helm.sh/hook-weight: '5'
    helm.sh/hook-delete-policy: before-hook-creation
spec:
  backoffLimit: 1
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: migrate-data
          image: '{{ .Values.image.registry }}/{{ .Values.image.name }}:{{ .Values.image.tag }}'
          command: ['node', 'scripts/data-migration.mjs']
          env:
            - name: SOURCE_DATABASE_URL
              valueFrom:
                secretKeyRef:
                  name: softmax-com-old-db-url
                  key: url
            - name: DATABASE_URL
              valueFrom:
                secretKeyRef:
                  name: {{ .Values.frontend.secret_name }}
                  key: DATABASE_URL
```

Gated by `.Values.data_migration.enabled` (default `true` for initial deploy, set to `false` after verification).

**Execution order:**

1. `db-migrate` (hook-weight 0): `prisma migrate deploy` — creates Prisma schema in metta DB.
2. `data-migration` (hook-weight 5): copies rows from old DB → new DB.
3. Pod rollout begins.

---

### Step 4: Data Migration Script

**New file:** `web/softmax.com/scripts/data-migration.mjs`

```javascript
// Copies all Prisma-managed tables from SOURCE_DATABASE_URL to DATABASE_URL.
// Inserts use ON CONFLICT DO NOTHING for idempotency.
// Order respects FK constraints.
```

**Insert order:**

1. `User` (no FKs)
2. `Account` (FK → User)
3. `Session` (FK → User)
4. `VerificationToken` (no FKs)
5. `Authenticator` (FK → User)
6. `ConsentRecord` (FK → User)
7. `GitHubTeamMember` (no FKs)
8. `MachineToken` (FK → User)
9. `FeedbackSession` (FK → User, self-FK) — insert with `forked_from_id = NULL`, then update self-references.
10. `FeedbackComment` (FK → FeedbackSession, User)
11. `FeedbackTextEdit` (FK → FeedbackSession, User)
12. `FeedbackTextComment` (FK → FeedbackSession, User)

**Behavior:**

- Single transaction on target.
- Source is read-only.
- Logs per-table row counts (inserted vs skipped).
- Exits non-zero on failure (blocks Helm rollout).

---

### Step 5: Alembic — Exclude Prisma Tables

**File:** `app_backend/alembic/env.py`

Add an `include_name` filter so Alembic autogenerate does not attempt to drop Prisma tables:

```python
PRISMA_TABLES = {
    "User", "MachineToken", "Account", "Session",
    "VerificationToken", "Authenticator", "ConsentRecord",
    "GitHubTeamMember", "FeedbackSession", "FeedbackComment",
    "FeedbackTextEdit", "FeedbackTextComment", "_prisma_migrations",
}

def include_name(name, type_, parent_names):
    if type_ == "table":
        return name not in PRISMA_TABLES
    return True
```

Pass `include_name=include_name` to both `context.configure()` calls (online and offline).

---

### Step 6: Local Dev — Single Database

**File: `metta/setup/tools/dev/postgres.py`**

Map `"softmax-com"` to `"metta"` in `get_db_uri()` so both services connect to the same local database.

**File: `metta/setup/tools/dev/process-compose.yaml`**

Remove the `postgres-init` service that runs `createdb softmax-com`.

**File: `metta/setup/tools/dev/cli.py`**

Update any explicit `get_db_uri("softmax-com")` calls to use `get_db_uri("metta")` (or rely on the mapping above).

---

### Rollback Strategy

1. The old softmax-com RDS is untouched and still running.
2. Rollback = revert `DATABASE_URL` in the K8s secret to the old connection string and redeploy.
3. No data is modified in the old database at any point.

---

### Local Validation (Pre-Production Dry Run)

Before deploying to any shared environment, validate the full consolidation locally against two real-ish databases to
surface naming conflicts, FK issues, and migration ordering problems.

**Prerequisites:**

- Docker running locally.
- A recent anonymized dump of the softmax-com database (or seed data covering all tables).
- `metta dev up` working (provisions the local metta database with Alembic migrations applied).

**Steps:**

1. **Stand up two local databases.**

   ```bash
   # Start the metta database via the normal dev flow
   metta dev up

   # Start a second ephemeral Postgres to act as the "old softmax-com" source
   docker run --name softmax-com-source -e POSTGRES_DB=softmax_com \
     -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres \
     -p 5433:5432 -d postgres:16-alpine
   ```

2. **Seed the source database with Prisma schema + data.**

   ```bash
   cd web/softmax.com

   # Point Prisma at the ephemeral source database
   export DATABASE_URL="postgresql://postgres:postgres@localhost:5433/softmax_com"

   # Apply Prisma migrations to create all tables
   npx prisma migrate deploy

   # Seed with test data (or restore an anonymized dump)
   npx prisma db seed  # or: pg_restore -d softmax_com dump.sql
   ```

3. **Run Prisma migrations against the metta database.**

   This simulates what the `db-migrate` Helm hook will do in production — creating Prisma tables in a database that
   already has Alembic-managed tables.

   ```bash
   # Point Prisma at the local metta database
   export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/metta"

   npx prisma migrate deploy
   ```

   **Check:** All migrations apply cleanly. No table name conflicts with existing Alembic tables.

4. **Run the data migration script.**

   ```bash
   export SOURCE_DATABASE_URL="postgresql://postgres:postgres@localhost:5433/softmax_com"
   export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/metta"

   node scripts/data-migration.mjs
   ```

   **Check:** Per-table row counts in logs match source. No FK constraint violations. Script exits 0.

5. **Run the data migration script a second time (idempotency check).**

   ```bash
   node scripts/data-migration.mjs
   ```

   **Check:** All rows report "skipped" (ON CONFLICT DO NOTHING). No errors. Row counts unchanged.

6. **Verify Alembic ignores Prisma tables.**

   ```bash
   cd ../../app_backend
   uv run alembic revision --autogenerate -m "test_no_prisma_tables"
   ```

   **Check:** The generated migration is empty (no `drop_table` for Prisma tables, no `create_table` either). Delete
   the generated file afterward.

7. **Verify application behavior.**

   ```bash
   # Start softmax.com against the metta database
   cd ../web/softmax.com
   export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/metta"
   npm run dev

   # In another terminal, start the observatory backend
   metta dev up
   ```

   **Check:** Login/signup works. Observatory API serves data. No 500s in either service.

8. **Cleanup.**

   ```bash
   docker stop softmax-com-source && docker rm softmax-com-source
   ```

**Exit criteria for production deploy:** All checks above pass. If any fail, fix the issue before proceeding.

---

### Verification Criteria

- [x] `prisma migrate deploy` succeeds against the metta database.
- [x] Data migration job logs matching row counts between source and target.
- [x] softmax.com login/signup works end-to-end.
- [x] Observatory API works without regressions.
- [x] `alembic revision --autogenerate` produces an empty migration (no Prisma tables detected).
- [x] `metta dev up` starts with a single database and both Prisma + Alembic migrations run cleanly.

---

### Follow-Up Work (Separate PRs)

1. Remove `data_migration.enabled` flag and migration job template.
2. Delete `softmax-com-old-db-url` K8s secret.
3. Take final snapshot of softmax-com RDS and decommission it (`db.tf` removal + `terraform apply`).
4. Remove `postgres-init` references from any remaining CI/scripts.

## Open Questions

1. **Spacelift dependency**: Is the observatory stack already outputting the DB URL, or does that need to be added? If
   Spacelift stack dependencies aren't set up, an alternative is to hardcode the secret ARN as a data source.

2. **Migration job image**: Should the migration script run in the softmax-com container image (has `pg` available via
   node_modules) or a lightweight `postgres:alpine` image using `pg_dump`/`pg_restore`?

3. **Prisma migrate in production**: The existing `db-migrate` Helm hook runs `prisma migrate deploy`. When it first
   targets the metta DB, it will create all Prisma tables from scratch (since `_prisma_migrations` won't exist there
   yet). After the data migration copies rows, the state should be consistent — validate locally first using the dry run
   steps above.
