---
name: do.local-softmax-com-website-auth
description:
  Use when starting or debugging a local `web/softmax.com` auth flow, including ngrok setup, GitHub callback setup,
  local observatory startup, and validating `cogames` login against the correct login server and API server.
---
# Local Softmax.com Website Auth

Use this when you need a real local `softmax.com` login flow that works from a browser, from `cogames login`, and from
local Observatory.

This skill is mainly for local auth wiring. If the task is to verify production Observatory admin or team-member state,
use the production lookup flow below instead of inferring from local setup.

**Announce at start:** `Checking ngrok, login-server wiring, and local Observatory, then starting the requested local auth flow.`

## Mental Model

There are two different servers in this flow:

- `--login-server`: the auth issuer. This is `softmax.com/api` or your local/ngrok-backed `web/softmax.com/api`.
- `--server`: the tournament API server. This is Observatory, for example `https://api.observatory.softmax-research.net`
  or a local Observatory backend like `http://127.0.0.1:60816`.

`cogames auth status` uses both:

1. load the saved token for `--login-server`
2. call `GET /whoami` on `--server`

If the token was minted by a local login server, local Observatory must validate against that same login server or
`auth status` may say `Authenticated as unknown`.

## Production Role Verification

Use this when someone asks whether a production Observatory user is a Softmax team member, a Softmax admin, or both.

- `Softmax team member` is determined by `softmax.com`, not by Observatory.
- `Softmax admin` is determined by Observatory `user_settings.admin`, but only after runtime auth has already required
  softmax-team membership.
- In `web/softmax.com`, `isSoftmaxTeamMember` is derived from linked GitHub accounts that appear in the
  `GitHubTeamMember` table.

### Production data sources

1. Observatory admin ids:
   - Query `user_settings.admin` from the private Observatory Postgres DB.
   - The DB is private, so from a laptop you usually need to run the query from inside an `observatory-backend` pod.
   - Read-only URI secret name: `observatory/readonly-db-uri`

2. softmax.com user/team-member resolution:
   - Call `https://softmax.com/api/users` with `X-Auth-Secret: <OBSERVATORY_AUTH_SECRET>`
   - `OBSERVATORY_AUTH_SECRET` lives in the `observatory-backend-env` Kubernetes secret in namespace `observatory`

### Example production check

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
```

Then match `ADMIN_IDS` against `USERS_JSON[*].id` and inspect `isSoftmaxTeamMember`.

## GitHub Callback URL

GitHub app install/settings page:

`https://github.com/organizations/Metta-AI/settings/installations/103285963`

For local testing, the callback must be:

`https://<your-ngrok-domain>/api/auth/callback/github`

Print both the GitHub settings URL and the exact callback URL for the user to open and add.

## ngrok Setup

Use `~/.config/ngrok/ngrok.yml`. If it does not exist, create it.

Prefer a domain that includes the human/worktree name, the local port, and a timestamp so it is not easily guessable.
Example pattern:

`yatharth-metta-3002-20260316-1522.ngrok.app`

Example config:

```yaml
version: 3
agent:
  authtoken: <NGROK_AUTH_TOKEN>
tunnels:
  app3002:
    proto: http
    addr: 127.0.0.1:3002
    domain: yatharth-metta-3002-20260316-1522.ngrok.app
```

Notes:

- `ngrok config check` is useful after editing.
- If the user is not logged in to ngrok, tell them to fix auth first:
  `https://dashboard.ngrok.com/get-started/your-authtoken`
- Start the tunnel in a named tmux session so it survives:

```bash
tmux kill-session -t ngrok-3002 2>/dev/null || true
tmux new-session -d -s ngrok-3002 "ngrok start --all --config ~/.config/ngrok/ngrok.yml"
```

Verify:

```bash
curl -fsS https://<your-ngrok-domain>/api/auth/providers
```

## Start Local Website

Fetch GitHub OAuth dev credentials from AWS Secrets Manager and pass them at runtime. Do not write secrets into repo
files.

```bash
cd /Users/yatharth/Documents/softmax/metta/login-flow

eval "$(
  aws secretsmanager get-secret-value \
    --secret-id github/oauth-dev \
    --query SecretString \
    --output text \
  | jq -r '"export GITHUB_CLIENT_ID=\(.GITHUB_CLIENT_ID)\nexport GITHUB_CLIENT_SECRET=\(.GITHUB_CLIENT_SECRET)"'
)"

PORT=3002
NEXTAUTH_URL="https://<your-ngrok-domain>"
DATABASE_URL="postgres://postgres:password@127.0.0.1:5433/softmax_com"
OBSERVATORY_API_URL="https://api.observatory.softmax-research.net"
OBSERVATORY_AUTH_SECRET="local-dev-observatory-secret"

tmux kill-session -t softmax-${PORT} 2>/dev/null || true
fuser -k "${PORT}"/tcp 2>/dev/null || true

tmux new-session -d -s softmax-${PORT} "
  cd /Users/yatharth/Documents/softmax/metta/login-flow/web/softmax.com && \
  DEV_AUTH_DISABLE_HACK=1 \
  NEXTAUTH_URL='${NEXTAUTH_URL}' \
  NEXTAUTH_SECRET='dev-nextauth-secret' \
  DATABASE_URL='${DATABASE_URL}' \
  OBSERVATORY_API_URL='${OBSERVATORY_API_URL}' \
  OBSERVATORY_AUTH_SECRET='${OBSERVATORY_AUTH_SECRET}' \
  GITHUB_CLIENT_ID='${GITHUB_CLIENT_ID}' \
  GITHUB_CLIENT_SECRET='${GITHUB_CLIENT_SECRET}' \
  pnpm exec next dev -p ${PORT}
"
```

Verify:

```bash
curl -fsS http://127.0.0.1:${PORT}/api/health
curl -fsS https://<your-ngrok-domain>/api/auth/providers
curl -fsS https://<your-ngrok-domain>/api/auth/providers | jq .
```

What to look for:

- `github` provider exists
- returned callback URLs use the same `NEXTAUTH_URL` you intended
- `OBSERVATORY_AUTH_SECRET` on the website matches the local Observatory backend

## Local Website DB vs Remote Observatory

Be explicit about whether the website auth DB is local or production, and
whether Observatory is local or remote.

Common split setup:

- local Next.js site on `http://127.0.0.1:3002`
- local softmax.com auth DB at `postgres://postgres:password@127.0.0.1:5432/softmax-com`
- remote Observatory API at `https://api.observatory.softmax-research.net`

In that setup, GitHub sign-in writes a **local** NextAuth/Prisma `User` row, but
remote Observatory policy ownership is keyed by the **production**
softmax.com `User.id` copied into the remote Observatory DB as `Policy.user_id`.

The website proxies to Observatory using trusted headers:

- `X-Auth-Secret`
- `X-User-Id`
- `X-User-Email`
- `X-User-Is-Softmax-Team-Member`

`mine=true` in Observatory is an exact `Policy.user_id == current_user.id`
filter. If local softmax.com `User.id` differs from the production
softmax.com `User.id`, "my policies" will appear empty even though GitHub login
works.

### Recommended fix for one-user local dev

Prefer aligning the **local softmax.com auth DB user id** to the production
softmax.com user id. Avoid app-layer header remapping hacks if DB alignment is
feasible.

For Yatharth's setup on 2026-04-01 / 2026-04-02:

- local softmax.com `User.id`: `dm9loyezzh88wi6amy0koaa5`
- production softmax.com / remote Observatory owner id:
  `rxk9ypkgy9mc59r8zwxot27m`

The correct fix was to rewrite the local auth DB row to use the production id
and update all referencing tables in the local `softmax-com` Postgres DB.

Tables to update:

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

## Start Local Observatory

The easiest local auth check is a local Observatory backend plus the local/ngrok-backed website as login issuer.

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
curl -i -H "X-Auth-Token: ${LOCAL_DEBUG_TOKEN}" http://127.0.0.1:60816/whoami
```

Expected response:

```json
{"user_email":"local-dev-user@example.com","is_softmax_team_member":true,"is_softmax_admin":false}
```

## End-to-End `cogames` Testing

Login against the local website auth server:

```bash
uv run cogames login \
  --login-server https://<your-ngrok-domain>/api \
  --force
```

Manual/agent-friendly flow:

```bash
uv run cogames login \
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

1. `cogames auth status` is not just token existence.
   It loads the token from `--login-server` and then calls `/whoami` on `--server`.
2. `--login-server` and `--server` must both make sense for the test you are doing.
   A local website is a login server. Observatory is the API server.
3. Tokens are issuer-scoped.
   A token minted by `https://yatharth-metta-3002-20260316-1522.ngrok.app/api` is valid there, but not necessarily at
   `https://softmax.com/api`.
4. If loopback callback cannot start or the browser is on a different machine, manual token paste still works.
5. If the website signs in successfully but internal-only pages still do not appear, inspect `GitHubTeamMember` rows in
   the website DB.
6. If some internal-only UI appears but backend-backed pages still deny access, check for an `OBSERVATORY_AUTH_SECRET`
   mismatch or a missing `OBSERVATORY_AUTH_SECRET` on the website process.

## Integration

Pairs well with:

- `agent-browser` for testing the browser flow
- `n.observatory-up` for local Observatory startup/debugging
- `db.run-and-triage` if the auth stack starts but specific endpoints still fail
