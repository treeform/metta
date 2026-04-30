---
name: do.local-softmax-com-website-auth
description:
  Use when starting or debugging a local `web/softmax.com` server. Explains how to wire auth correctly, using production Observatory vs local Observatory, ngrok setup, GitHub callback setup, local observatory startup, validating `cogames` login against the correct login server and API server
---
# Running softmax.com locally

## Minimum to start

Use this when you want a local `softmax.com` server talking to the production Observatory API.

```bash
for PORT in 3002 3003 3004; do
  lsof -iTCP:${PORT} -sTCP:LISTEN -n -P >/dev/null || break
done
REPO=/Users/yatharth/Documents/softmax/metta/website-login-flow
NGROK_DOMAIN="https://yatharth-softmax-dot-com-${PORT}.ngrok.app"
lsof -iTCP:${PORT} -sTCP:LISTEN -n -P || true
tmux has-session -t ngrok-${PORT} 2>/dev/null || tmux new-session -d -s ngrok-${PORT} "ngrok start app${PORT} --config ~/.config/ngrok/ngrok.yml --log stdout"
uv run python -m metta.setup.tools.dev.cli postgres up -d
uv run python -m metta.setup.tools.dev.cli softmax-com-db-migrate
tmux kill-session -t softmax-${PORT} 2>/dev/null || true
tmux new-session -d -s softmax-${PORT} "cd ${REPO} && env NEXTAUTH_URL='${NGROK_DOMAIN}' uv run python -m metta.setup.tools.dev.cli softmax-com --backend prod --port ${PORT}"
curl -fsS ${NGROK_DOMAIN}/api/auth/providers | jq .
curl -fsS http://127.0.0.1:${PORT}/api/health
tmux capture-pane -p -t softmax-${PORT}:0.0 | tail -n 40
```

Notes:

- `softmax.com` still needs the local `softmax-com` Postgres database even when `--backend prod` is used. `--backend prod`
  only switches Observatory API calls to production.
- On a routine restart, do not re-run migrations unless schema/setup changed. `softmax-com-db-migrate` is only needed if the
  local auth DB may not be initialized yet.


## Overview

**Observatory API service.** This service consists of:

- Python backend API server with code in `app_backend/`
- Postgres database for things like `policies`, `seasons`, `matches`, etc.

- _In local_:
  - The observatory backend is served at `http://127.0.0.1:8000`.
  - The database is at `postgres://postgres:password@127.0.0.1:5432/metta`.
- _In production_:
  - The observatory backend is served to `https://api.observatory.softmax-research.net`.
  - The database is in AWS, not accessible from the public internet, but you can connect to it via a Kubernetes pod.

**`softmax.com` web service.** This service consists of:

- Next.js web server with code in `web/softmax.com`, with client-side code and server-side code, including:
  - General marketing website and blog stuff
  - The Softmax Dashboard (AJA Observatory frontend) at `/observatory` with code in `web/softmax.com/src/observatory`
  - A proxy to the Observatory API service at `/api/observatory`.
- Postgres database for auth state, like `Session`, `User`, `MachineToken`, `GitHubTeamMember`, etc.

- _In local_:
  - It's served to `http://localhost:3002`, `http://localhost:3003`, etc.
  - These get tunnelled by ngrok to `https://yatharth-softmax-dot-com-3002.ngrok.app`, `https://yatharth-softmax-dot-com-3003.ngrok.app`, etc.
  - Database is `postgres://postgres:password@127.0.0.1:5432/softmax-com`
- _In production_:
  - It serves to `https://softmax.com`.
  - The database is in AWS, not accessible over the public internet, but you can connect to it via a Kubernetes pod.
- _In GitHub branch previews_: (we don't care about these).

**`cogames` CLI.** Code lives at `packages/cogames`, published to PyPi.

**Common setups.** The two common setups are:

- Local web server, local observatory
- Local web server, production observatory



## Starting `softmax.com` web server locally

To start it connected to the production Observatory:

```bash
cd <correct worktree>
tmux kill-session -t softmax-<port> 2>/dev/null || true
tmux new-session -d -s softmax-<port> "cd /Users/yatharth/Documents/softmax/metta/website-2 && env NEXTAUTH_URL='https://yatharth-softmax-dot-com-<port>.ngrok.app' uv run python -m metta.setup.tools.dev.cli softmax-com --backend prod --port <port>"
```

Then go start the ngrok process too (see next section).

The `<port>` may be 3002 or 3003 or 3004.

Note the use of tmux session names like `softmax-<port>`. Running in tmux means different Codex sessions can easily interact with the same process.

To connect it to local observatory, change `--backend prod` to `--backend local`.

Verify:

```bash
curl -fsS http://127.0.0.1:${PORT}/api/health
curl -fsS https://<your-ngrok-domain>/api/auth/providers
curl -fsS https://<your-ngrok-domain>/api/auth/providers | jq .
tmux capture-pane -p -t softmax-${PORT}:0.0 | tail -n 40
```

What to look for:

- `github` provider exists
- returned callback URLs use the same `NEXTAUTH_URL` you intended
- for a local Observatory backend, `OBSERVATORY_AUTH_SECRET` on the website
  matches the local backend
- for a production Observatory backend, the website process uses the real
  production `OBSERVATORY_AUTH_SECRET` from `observatory-backend-env`

Before starting the website, make sure the local website auth DB is available:

```bash
uv run python -m metta.setup.tools.dev.cli postgres up -d
```

If Docker or OrbStack is not running, the website may still boot, but `/api/health` will return `503` because Prisma cannot
reach `127.0.0.1:5432`.



## Starting ngrok tunnels

Use `~/.config/ngrok/ngrok.yml`. If it does not exist, create it.

Before choosing a port, check which local frontend ports are already in use:

```bash
lsof -iTCP:3002 -sTCP:LISTEN -n -P || true
lsof -iTCP:3003 -sTCP:LISTEN -n -P || true
lsof -iTCP:3004 -sTCP:LISTEN -n -P || true
```

If the requested port is already occupied, pick the next available port instead of stomping the existing server.

Prefer a predictable domain that includes the human/worktree name and local port.
Example pattern:

`yatharth-softmax-dot-com-3004.ngrok.app`

Example config:

```yaml
version: 3
agent:
  authtoken: <NGROK_AUTH_TOKEN>
tunnels:
  app3002:
    proto: http
    addr: 127.0.0.1:3002
    domain: yatharth-softmax-dot-com-3002.ngrok.app
  app3003:
    proto: http
    addr: 127.0.0.1:3003
    domain: yatharth-softmax-dot-com-3003.ngrok.app
  app3004:
    proto: http
    addr: 127.0.0.1:3004
    domain: yatharth-softmax-dot-com-3004.ngrok.app
```

Notes:

- `ngrok config check` is useful after editing.
- If the user is not logged in to ngrok, tell them to fix auth first:
  `https://dashboard.ngrok.com/get-started/your-authtoken`
- Start the tunnel in a named tmux session so it survives.
- Use one tmux session per port, named `ngrok-<port>`.
- Use the same `<port>` you picked for the local website server.

```bash
tmux kill-session -t ngrok-<port> 2>/dev/null || true
tmux new-session -d -s ngrok-<port> "ngrok start app<port> --config ~/.config/ngrok/ngrok.yml --log stdout"
```

Verify:

```bash
curl -fsS https://<your-ngrok-domain>/api/auth/providers
tmux capture-pane -p -t ngrok-<port>:0.0 | tail -n 40
```

If `ngrok-<port>` already exists, reuse it instead of restarting it.


## Starting observatory locally

You don't need to do any of this if connecting to production observatory.

First, get supporting services up:

```bash
uv run python -m metta.setup.tools.dev.cli up server
curl http://127.0.0.1:8090/processes
```

In practice, process-compose may leave `server` skipped while `localstack` and `jaeger` come up. If that happens, start
the backend directly.

Port `8000` may already be in use on some machines. If so, pick a free port such as `60816`.

```bash
env \
  HOST=127.0.0.1 \
  PORT=60816 \
  RUN_MIGRATIONS=true \
  STATS_DB_URI='postgres://postgres:password@127.0.0.1:5432/metta' \
  AWS_ENDPOINT_URL_S3='http://127.0.0.1:4566' \
  EVAL_S3_BUCKET='eval-bucket' \
  OBSERVATORY_AUTH_SECRET='local-dev-observatory-secret' \
  MACHINE_TOKEN='local-dev-user@example.com' \
  DEBUG_USER_EMAIL='local-dev-user@example.com' \
  LOCAL_DEV=true \
  LOGIN_SERVICE_URL='https://<your-ngrok-domain>' \
  uv run python app_backend/src/metta/app_backend/server.py
```

Critical detail:

- `LOGIN_SERVICE_URL` must point at the same website that minted the token.
- If it stays at the default `https://softmax.com`, a token from your local/ngrok login server will be treated as
  invalid by local Observatory and `/whoami` may return `user_email: "unknown"`.
- `OBSERVATORY_AUTH_SECRET` must be set on both the website and the local Observatory backend, and the values must
  match.
- If the website is missing `OBSERVATORY_AUTH_SECRET`, UI that checks the website DB directly may show Softmax-only
  controls, while backend-backed pages like `/observatory/episode-jobs` still return `Access Restricted`.

Verify Observatory:

```bash
LOCAL_DEBUG_TOKEN='<local-debug-token>'
curl -i -H "Authorization: Bearer ${LOCAL_DEBUG_TOKEN}" http://127.0.0.1:60816/whoami
```

Expected response:

```json
{"user_email":"local-dev-user@example.com","is_softmax_team_member":true,"is_softmax_admin":false}
```

## Understanding and debugging authentication

**Authentication story for `softmax.com` and observatory services.** The server-side `softmax.com` web service calls the Observatory API server by passing in the following headers:

- `X-Auth-Secret`: The observatory secret, proof that the caller is the trusted website service, not a random client.
- `X-User-Id`: The website’s canonical user id for the logged-in user, if session auth was available.
- `X-User-Email`: The user’s email as known by the website.
- `X-User-Is-Softmax-Team-Member`: Whether the website believes this user is a Softmax team member.

The client-side Next.js code calls the `softmax.com` proxy at `/api/observatory`, which validates the session auth, makes the upstream call to the Observatory API server with the headers above, then returns the response to the client-side code.

**GitHub sign-in with session auth for `softmax.com`.** The `softmax.com` web service maintains NextAuth session cookies, and has GitHub sign-in.

The GitHub app install/settings page is `https://github.com/organizations/Metta-AI/settings/installations/103285963`. For local testing, the callback must be `https://<your-ngrok-domain>/api/auth/callback/github`. When setting up a new ngrok URL, print both the GitHub settings URL and the exact callback URL for the user to open and add.

To autonomously test the parts of the website behind a log in, use `agent-browser` with a persistent profile named `softmax`. Ask the user to log into GitHub with their account. Then you can autonomously sign in with GitHub, test protected pages, etc.

**User ID alignment between `softmax.com` and observatory services.** The `Policy.user_id` table column the Observatory database needs to align with the `User.id` table column in the `softmax.com` database.

E.g., when the `softmax.com` sets `?mine=true` in one of the Observatory API endpoints, the `softmax.com` service sends the User ID as it knows to the Observatory API in `X-User-Id`, which directly filters by `Policy.user_id == current_user.id`.

So when running the local web server with production observatory, it's good to set the `id` of the `User` row locally for the user we care about to match the `id` in the production Observatory tables.

E.g., for Yatharth's setup on 2026-04-01, the production `softmax.com`/Observatory user id was `rxk9ypkgy9mc59r8zwxot27m`.

You can rewrite the local auth DB row to use the production id and update all referencing tables in the local `softmax-com` Postgres DB. Tables to update:

- `"Account"."userId"`
- `"Session"."userId"`
- `"MachineToken"."userId"`
- `"ConsentRecord"."userId"`
- `"Authenticator"."userId"`
- `"User".id`

Because of FK and unique-email constraints, the safe pattern is:

1. Start a transaction.
2. Read the source local user row.
3. Temporarily clear the old row's `email`.
4. Insert a cloned `"User"` row under the production id.
5. Repoint child tables to the production id.
6. Delete the old local-id row.
7. Commit.

Do this only in the **local** `softmax-com` DB, not in production.

**User roles.** There's three access levels:

- External
- Softmax team member
- Softmax admin

They are determined as follows.

- `Softmax team member` is determined by `web/softmax.com`, not by Observatory.
  - `isSoftmaxTeamMember` is derived from linked GitHub accounts that appear in the `GitHubTeamMember` table.
  - You can call `https://<web server url>/api/users` with `X-Auth-Secret: <OBSERVATORY_AUTH_SECRET>`.
  - The production `OBSERVATORY_AUTH_SECRET` lives in the `observatory-backend-env` Kubernetes secret in namespace `observatory`.

- `Softmax admin` is determined by Observatory `user_settings.admin`, but only after runtime auth has already required
  softmax-team membership.
    - Query `user_settings.admin` from the Observatory Postgres DB.
   - The DB is private, so from a laptop you usually need to run the query from inside an `observatory-backend` pod.
   - Read-only URI secret name: `observatory/readonly-db-uri`

### Populating local `GitHubTeamMember`

If local GitHub sign-in works but the site still says the user is not a Softmax
team member, inspect the website auth DB first.

Before running any of these commands, point `SOFTMAX_COM_DB_URI` at the auth DB
used by the running `softmax.com` process. For the standard local setup this is
usually `postgres://postgres:password@127.0.0.1:5432/softmax-com`, but do not
hardcode that if the website is using some other DB.

```bash
export SOFTMAX_COM_DB_URI='<website auth db uri>'
```

Then inspect the current table contents:

```bash
node - <<'NODE'
const {Client}=require('./web/softmax.com/node_modules/pg');
const connectionString = process.env.SOFTMAX_COM_DB_URI;
if (!connectionString) throw new Error('SOFTMAX_COM_DB_URI is required');
const client=new Client({connectionString});
(async()=>{
  await client.connect();
  const res=await client.query('select count(*)::int as count from "GitHubTeamMember"');
  console.log(res.rows[0]);
  await client.end();
})().catch((error)=>{console.error(error); process.exit(1);});
NODE
```

If the table is empty, prefer the real org sync when the GitHub App secret is
available:

```bash
uv run python - <<'PY'
import json
import os
import subprocess
from softmax_common.aws.secrets_manager import get_secretsmanager_secret

secret = json.loads(get_secretsmanager_secret("github/softmax-com-app", require_exists=True))
env = os.environ.copy()
env["DATABASE_URL"] = os.environ["SOFTMAX_COM_DB_URI"]
env["GITHUB_APP_CLIENT_ID"] = str(secret["client_id"])
env["GITHUB_APP_INSTALLATION_ID"] = str(secret["installation_id"])
env["GITHUB_APP_PEM"] = secret["pem"]
subprocess.run(["pnpm", "--dir", "web/softmax.com", "update-softmax-team"], check=True, env=env)
PY
```

If you only need to unblock one local user, a direct insert is also fine.
Critical detail: `GitHubTeamMember.userId` is the linked GitHub numeric account
id from `Account.providerAccountId`, not the website `User.id`.

Find the linked GitHub account:

```bash
node - <<'NODE'
const {Client}=require('./web/softmax.com/node_modules/pg');
const connectionString = process.env.SOFTMAX_COM_DB_URI;
if (!connectionString) throw new Error('SOFTMAX_COM_DB_URI is required');
const client=new Client({connectionString});
(async()=>{
  await client.connect();
  const res=await client.query(`
    select
      u.id as website_user_id,
      u.email,
      u.name,
      a."providerAccountId" as github_account_id
    from "User" u
    join "Account" a on a."userId" = u.id
    where a.provider = 'github'
    order by u."createdAt" desc
  `);
  console.log(JSON.stringify(res.rows, null, 2));
  await client.end();
})().catch((error)=>{console.error(error); process.exit(1);});
NODE
```

Then upsert the team-member row using the GitHub numeric id and login:

```bash
node - <<'NODE'
const {Client}=require('./web/softmax.com/node_modules/pg');
const connectionString = process.env.SOFTMAX_COM_DB_URI;
if (!connectionString) throw new Error('SOFTMAX_COM_DB_URI is required');
const client=new Client({connectionString});
(async()=>{
  await client.connect();
  await client.query(`
    insert into "GitHubTeamMember" ("userId", "login")
    values ($1, $2)
    on conflict ("userId") do update set login = excluded.login
  `, ['1520684', 'yatharth']);
  await client.end();
})().catch((error)=>{console.error(error); process.exit(1);});
NODE
```

**Checking admin status.**

  ```bash
  aws eks update-kubeconfig --name main --region us-east-1 --alias softmax-main

  AUTH_SECRET="$(
    kubectl --context softmax-main -n observatory get secret observatory-backend-env \
      -o jsonpath='{.data.OBSERVATORY_AUTH_SECRET}' | base64 --decode
  )"

  ADMIN_IDS="$(
    kubectl --context softmax-main -n observatory exec deploy/observatory-backend -- \
      psql \"$(aws secretsmanager get-secret-value \
        --secret-id observatory/readonly-db-uri \
        --query SecretString --output text)\" \
        -Atc \"SELECT user_id FROM user_settings WHERE admin IS TRUE ORDER BY user_id\"
  )"

  USERS_JSON="$(curl -fsS https://softmax.com/api/users -H \"X-Auth-Secret: ${AUTH_SECRET}\")"

  # Then match `ADMIN_IDS` against `USERS_JSON[*].id` and inspect `isSoftmaxTeamMember`.
  ```


## Authenticating `cogames` CLI

### How authentication works in `cogames` CLI

Auth works by user typing in `cogames auth login`, which opens a browser window to the `softmax.com` service at `/cli-login`, which helps mint a machine token to use in the `softmax.com` database, and that the CLI stores.

Then the `cogames` CLI makes requests to the observatory API directly at `https://api.observatory.softmax-research.net` by setting the `Authorization` bearer header. The observatory service then calls `/api/validate` in the `softmax.com` service which validates the token.

The `cogames` CLI can also hit the `softmax.com` proxy to the observatory API service, which will work because the proxy forwards the `Authorization` header, but this is uncommon.

### Verifying and testing auth in `cogames` CLI

There are two different servers in this flow:

- `--login-server`: the auth issuer. This is `softmax.com/api` or your local/ngrok-backed `web/softmax.com/api`.
- `--server`: the tournament API server. This is Observatory, for example `https://api.observatory.softmax-research.net`
  or a local Observatory backend like `http://127.0.0.1:60816`.

`cogames auth status` uses both:

1. load the saved token for `--login-server`
2. call `GET /whoami` on `--server`

If the token was minted by a local login server, local Observatory must validate against that same login server or
`auth status` may say `Authenticated as unknown`.

Common flow:

```bash
uv run cogames auth login \
  --login-server https://<your-ngrok-domain>/api \
  --force
```

Manual/agent-friendly flow:

```bash
uv run cogames auth login \
  --login-server https://<your-ngrok-domain>/api \
  --force \
  --no-browser
```

The CLI prints a URL and waits for token paste. The hosted completion page also attempts localhost callback in the
background, but manual paste is still the primary fallback.

If needed:

```bash
uv run cogames auth set-token '<TOKEN>' --login-server https://<your-ngrok-domain>/api
uv run cogames auth get-token --login-server https://<your-ngrok-domain>/api
```

Validate token directly against the login issuer:

```bash
TOKEN=$(uv run cogames auth get-token --login-server https://<your-ngrok-domain>/api)
curl -i -H "Authorization: Bearer $TOKEN" https://<your-ngrok-domain>/api/validate
```

Check the token against local Observatory:

```bash
uv run cogames auth status \
  --login-server https://<your-ngrok-domain>/api \
  --server http://127.0.0.1:60816
```

Expected when wired correctly:

```text
Authenticated as <real user email>
```

If it prints `Authenticated as unknown`, the most likely cause is that local Observatory is still validating against the
wrong `LOGIN_SERVICE_URL`.


## Common Gotchas

- **Tokens are issuer-scoped.** A token minted by `https://yatharth-metta-3002-20260316-1522.ngrok.app/api` is valid there, but not necessarily at `https://softmax.com/api`.
- If the website signs in successfully but internal-only pages still do not appear, inspect `GitHubTeamMember` rows in the `softmax.com` DB.
- If some internal-only UI appears but backend-backed pages still deny access, check for an `OBSERVATORY_AUTH_SECRET` mismatch or a missing `OBSERVATORY_AUTH_SECRET` on the website process.
- If `/api/health` returns `503` with `Can't reach database server at 127.0.0.1:5432`, this means the local `softmax-com` Postgres database is down. Commonly Docker or OrbStack is not running. Fix is `uv run python -m metta.setup.tools.dev.cli postgres up -d`. Confirm with `curl -fsS http://127.0.0.1:<port>/api/health`. If `postgres up -d` fails with a Docker socket error, start Docker/OrbStack first.
- If you get `prisma: command not found`, the cause is the JS workspace install is missing or incomplete. Fix is `pnpm -C web/softmax.com exec prisma --version`. If that fails, install workspace dependencies before retrying.


## Integration

Pairs well with:

- `agent-browser` for testing the browser flow
- `n.observatory-up` for local Observatory startup/debugging
- `db.run-and-triage` if the auth stack starts but specific endpoints still fail
