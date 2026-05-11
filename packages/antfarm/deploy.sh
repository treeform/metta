#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${BUILD_WORKSPACE_DIRECTORY:-}" ]]; then
  echo "deploy.sh must be invoked via \`bazel run\`" >&2
  exit 1
fi

cd "$BUILD_WORKSPACE_DIRECTORY/packages/antfarm"
exec ./node_modules/.bin/tsx alchemy.run.ts "$@"
