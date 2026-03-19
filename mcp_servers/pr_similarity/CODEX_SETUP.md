# Codex CLI Setup

1. Install the server from the repo root:

   ```bash
   uv pip install -e mcp_servers/pr_similarity
   ```

2. Ensure `GEMINI_API_KEY` is exported in the shell where you launch Codex:

   Optional cache override:

   ```bash
   export PR_SIMILARITY_CACHE_PATH="/absolute/path/to/mcp_servers/pr_similarity/cache/pr_embeddings"
   ```

3. Register the server explicitly if you want it available in Codex:

   ```bash
   codex mcp add --env GEMINI_API_KEY="$GEMINI_API_KEY" metta-pr-similarity metta-pr-similarity-mcp
   ```

   Metta does not auto-register this MCP for Codex anymore.

4. Open a new Codex session in this directory and verify with `codex mcp list`.

5. Ask Codex to call `find_similar_prs` with a short description. You should receive JSON output listing the top
   matching PRs from the cache. Pass `min_merged_at` (ISO 8601) if you want to ignore PRs merged before a specific date.
