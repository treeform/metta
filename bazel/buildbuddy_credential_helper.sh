#!/usr/bin/env bash
# Bazel credential helper that injects BuildBuddy auth from $BUILDBUDDY_API_KEY.
# Wired in .bazelrc under --config=remote. Keep the env var out of files
# (use direnv, ~/.bashrc, GitHub Actions secrets, etc).
set -euo pipefail

cat > /dev/null

: "${BUILDBUDDY_API_KEY:?BUILDBUDDY_API_KEY is not set; export it (e.g. via direnv) before using --config=remote}"

printf '{"headers": {"x-buildbuddy-api-key": ["%s"]}}\n' "$BUILDBUDDY_API_KEY"
