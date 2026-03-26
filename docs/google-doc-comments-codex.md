# Google Doc Comments in Codex

These helper scripts let Codex read Google Doc comment threads without storing any OAuth secrets in the repo.

## Files

- `scripts/google_doc_comments_common.py`: shared auth-path and scope helpers used by both scripts.
- `scripts/google_doc_comments_auth.py`: upgrades the local OAuth token to include Google Drive readonly scope.
- `scripts/google_doc_comments_mcp.py`: exposes Google Doc comments through an MCP server for Codex.

## Local Auth Files

By default the scripts read from:

- `~/.config/gdocs/client_secret.json`
- `~/.config/gdocs/token.json`

Override them with environment variables if needed:

- `GDOCS_AUTH_DIR`
- `GDOCS_CLIENT_SECRET_PATH`
- `GDOCS_TOKEN_PATH`
- `GDOCS_API_BASE_URL`

## Authorize

```bash
uv run python scripts/google_doc_comments_auth.py
```

This opens a local OAuth flow and stores the refreshed token outside the repo.

## Register the MCP Server

```bash
codex mcp add google-doc-comments -- \
  /absolute/path/to/.venv/bin/python \
  /absolute/path/to/repo/scripts/google_doc_comments_mcp.py
```

Start a new Codex session after registration so the tool is available in the next session.

## Expected Tool Call

Use the MCP tool `get_google_doc_comments` with either:

- a full Google Doc URL
- a raw Drive file ID

Arguments:

- `document_url_or_id`
- `include_resolved`
- `include_deleted`
- `page_size` (per Google Drive API page; the helper follows pagination automatically)

## Common Failure

If the token is valid but reads fail with `SERVICE_DISABLED` or `accessNotConfigured`, the OAuth client project behind
`client_secret.json` does not have Google Drive API enabled yet. Enable `drive.googleapis.com` for that project and try
again.
