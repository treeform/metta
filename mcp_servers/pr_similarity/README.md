# PR Similarity MCP Server

Model Context Protocol (MCP) server that exposes the PR similarity search tool backed by Gemini embeddings. It lets
coding agents send a bug description and fetch the most relevant historical pull requests from the `pr_embeddings.json`
cache.

## Installation

```bash
uv pip install -e mcp_servers/pr_similarity
```

## Environment

| Variable                   | Purpose                                            | Required | Default                                                                   |
| -------------------------- | -------------------------------------------------- | -------- | ------------------------------------------------------------------------- |
| `GEMINI_API_KEY`           | API key used to call the Gemini embedding endpoint | ✅       | –                                                                         |
| `PR_SIMILARITY_CACHE_PATH` | Override location for the embeddings cache         | ❌       | `mcp_servers/pr_similarity/cache/pr_embeddings` (writes `.json` + `.npz`) |

## Usage

Start the server (it speaks stdio MCP):

```bash
metta-pr-similarity-mcp
```

Once running, agents can invoke the `find_similar_prs` tool with:

```json
{
  "name": "find_similar_prs",
  "arguments": {
    "description": "network error when saving eval runs",
    "top_k": 3,
    "api_key": "AIza... (optional override)",
    "min_merged_at": "2025-01-01T00:00:00Z"
  }
}
```

The response is a JSON blob containing ranked PR metadata (including `merged_at` timestamps) along with their similarity
scores. Pass `min_merged_at` (ISO 8601) to exclude PRs merged before a given moment.

## Refreshing the cache

Regenerate embeddings after notable repository changes with:

```bash
python mcp_servers/pr_similarity/build_cache.py
```

Upload the resulting `pr_embeddings.json` and `pr_embeddings.npz` to the hosting bucket
(`s3://softmax-public/pr-cache/`) so other users receive the updated merge timestamps.

## Client integration

### Claude Desktop

Metta does not auto-register this MCP for Claude anymore. Add it explicitly if you want it available:

```bash
claude mcp add --transport stdio metta-pr-similarity --env GEMINI_API_KEY="$GEMINI_API_KEY" -- metta-pr-similarity-mcp
```

### Codex CLI

Metta does not auto-register this MCP for Codex anymore. Add it explicitly if you want it available:

```bash
codex mcp add --env GEMINI_API_KEY="$GEMINI_API_KEY" metta-pr-similarity metta-pr-similarity-mcp
```

Make sure the executable is on `PATH` (e.g. use the repo virtualenv). Once wired up, Codex and Claude can query the same
similarity data the original CLI script uses.
