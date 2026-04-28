# GitHub Actions Workflow Review

Review changes to CI/CD workflows for correctness and security.

## Check for these issues

- **Permissions**: Every workflow and job should declare the minimal `permissions` it needs. Flag any workflow missing an explicit `permissions` block or using overly broad scopes (e.g., `contents: write` when only `read` is needed).
- **Secret exposure**: Secrets must never appear in `run:` scripts via string interpolation (`${{ secrets.X }}`). Use environment variables instead. Flag any secret passed directly into a shell command.
- **Conditional logic**: Verify `if:` expressions evaluate correctly. Common mistakes: missing quotes around expressions, wrong `needs.<job>.outputs` references, using `==` instead of `contains()` for label checks.
- **Token usage**: This repo uses a CI GitHub App (`CI_APP_CLIENT_ID` / `CI_APP_PRIVATE_KEY`) via `actions/create-github-app-token`. Verify new workflows use the app token pattern rather than `secrets.GITHUB_TOKEN` when elevated permissions are needed.
- **Concurrency**: Workflows triggered by `pull_request` should have a `concurrency` group keyed on `github.head_ref` to cancel stale runs. Missing concurrency groups waste runner minutes.
- **Timeouts**: Jobs that run external tools or tests should have `timeout-minutes` set. Flag jobs without timeouts that could hang.
- **Runner selection**: This repo uses Blacksmith runners (`blacksmith-2vcpu-ubuntu-2404`, `blacksmith-4vcpu-ubuntu-2404`). Flag any workflow using `ubuntu-latest` for non-trivial jobs.
