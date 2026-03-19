# Claude Desktop Setup

Steps to expose the PR similarity MCP server to Claude Desktop.

1. Install the server (from the repo root):

   ```bash
   uv pip install -e mcp_servers/pr_similarity
   ```

2. Ensure `GEMINI_API_KEY` is exported in the shell where you launch Claude Desktop (or in its settings).

   Optionally override the cache location:

   ```bash
   export PR_SIMILARITY_CACHE_PATH="/absolute/path/to/mcp_servers/pr_similarity/cache/pr_embeddings"
   ```

3. Register the server explicitly if you want it available in Claude:

   ```bash
   claude mcp add --transport stdio metta-pr-similarity --env GEMINI_API_KEY="$GEMINI_API_KEY" -- metta-pr-similarity-mcp
   ```

   Metta does not auto-register this MCP for Claude anymore.

4. Restart Claude Desktop so it reloads the MCP configuration.

5. You should see `metta-pr-similarity` listed in the MCP servers panel. Use the `find_similar_prs` tool with a short
   bug description to sanity check the connection, optionally including a `min_merged_at` ISO timestamp to restrict
   results to recent merges.
