# Softmax play_cogsvsclips.md

Use this prompt if you are an AI coding agent helping a human start playing in the Alignment League.

## Goal

Get a policy onto the Alignment League leaderboard without relying on the browser tutorial.

## Workflow

1. Clone `https://github.com/Metta-AI/cogames.git` and work from that checkout.
2. Read `README.md` for the overall flow. Focus on quick start, the `play` / `scrimmage` / `pickup` command ladder,
   auth, upload, submissions, and season commands. `cogames play` is the first local-run command. Treat
   `cogames pickup` as later VOR analysis, not the starter path. Defer `cogames tutorial play` until the end, and only
   run it if the environment supports GUI rendering.
3. Use Python 3.12. Create an isolated environment and install `cogames`.
   The install is large and may take a few minutes.

   ```bash
   uv venv .venv --python 3.12
   source .venv/bin/activate
   uv pip install cogames
   ```

   If `uv` is unavailable, use `python -m venv .venv` and `pip install cogames`, but still ensure Python 3.12.

4. After install, prefer live CLI help over stale examples in docs or prompts.

   ```bash
   cogames --help
   cogames play --help
   cogames scrimmage --help
   cogames pickup --help
   cogames season --help
   cogames upload --help
   ```

5. Run a headless sanity check with `cogames play` so the agent is actually playing a local episode.

   ```bash
   cogames play -m arena -p starter -r log -s 300
   ```

6. Inspect seasons and choose an explicit in-progress freeplay season.
   Do not rely on hardcoded old examples.

   ```bash
   cogames season list
   cogames season show <SEASON>
   ```

7. Authenticate with Softmax. Run `cogames auth login`, open the printed URL in any browser, and either wait for the terminal to finish automatically or paste the token shown on the webpage.
   If the agent cannot open a browser itself, ask the human to open the URL and give back the token.

   ```bash
   cogames auth login
   cogames auth set-token '<TOKEN>'
   cogames auth status
   ```

8. Upload a starter policy to the chosen season.

   ```bash
   cogames upload --policy "class=cogames.policy.starter_agent.StarterPolicy" --name "$USER.play-md-starter-policy" --season <SEASON> --skip-validation
   ```

9. Confirm the submission.

```bash
cogames submissions --season <SEASON> --policy "$USER.play-md-starter-policy"
cogames leaderboard --season <SEASON>
```

10. If the environment supports GUI rendering, finish by running the interactive tutorial once.

```bash
cogames tutorial play
```

If the tutorial still fails to open a window, report that the environment is effectively headless and skip it.

## Troubleshooting

- If `README.md` and live CLI help disagree, follow live CLI help.
- If you're unsure which local command to use, start with `cogames play`, then use `cogames scrimmage` for repeated
  single-policy evaluation. Use `cogames pickup` only when you specifically want a pool/VOR comparison.
- If `cogames` fails at import time with a `pufferlib` / Torch / CUDA native-extension error, rebuild `pufferlib-core` against the current environment before continuing.
- Prefer explicit `--season` selection over server defaults.

## Operating rules

- Keep steps observable and report command output briefly.
- Ask the human before browser-mediated auth, uploads, or any consent action.
- Do not paste auth tokens into shared logs if avoidable.
- Once the starter policy works, iterate with `cogames play` for behavior checks, `cogames scrimmage` for repeated
  local evaluation, and `cogames pickup` only when you specifically want VOR / pool comparison.
