#!/usr/bin/env bash
set -euo pipefail

STORAGE_STATE_PATH="${PROFILE_STORAGE_STATE:-$HOME/.cache/vibeservatory-profile/storage-state.json}"
PROFILE_URL="${PROFILE_URL:-https://vibeservatory.softmax-research.net/profile}"

mkdir -p "$(dirname "$STORAGE_STATE_PATH")"

echo "Launching interactive browser login to capture storage state..."
echo "Target URL: $PROFILE_URL"
echo "Storage output: $STORAGE_STATE_PATH"
echo "After login is complete, close the browser window to finish capture."

npx --yes playwright open --browser=chromium --save-storage="$STORAGE_STATE_PATH" "$PROFILE_URL"

echo "Saved: $STORAGE_STATE_PATH"
