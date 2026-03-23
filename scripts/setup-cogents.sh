#!/bin/bash
# Clone the cogents repo (if needed) and wire up symlinks.
#
# Usage:
#   ./scripts/setup-cogents.sh              # Auto-detect sibling directory
#   COGENTS_PATH=/custom/path ./scripts/...  # Override location

set -euo pipefail

REPO_ROOT=$(git rev-parse --show-toplevel 2> /dev/null || pwd)
COGENTS_DIR="${COGENTS_PATH:-$(dirname "$REPO_ROOT")/cogents}"
COGENTS_REPO="${COGENTS_REPO:-git@github.com:Metta-AI/cogents.git}"

update_existing_checkout() {
  if [ ! -d "$COGENTS_DIR/.git" ]; then
    return
  fi

  branch=$(git -C "$COGENTS_DIR" branch --show-current)
  if [ "$branch" != "main" ]; then
    echo "Warning: cogents is on branch '${branch:-detached}'; skipping auto-update."
    return
  fi

  if [ -n "$(git -C "$COGENTS_DIR" status --short)" ]; then
    echo "Warning: cogents has local changes; skipping auto-update."
    return
  fi

  if ! git -C "$COGENTS_DIR" fetch origin > /dev/null 2>&1; then
    echo "Warning: failed to fetch cogents origin; leaving existing checkout as-is."
    return
  fi

  behind=$(git -C "$COGENTS_DIR" rev-list --count HEAD..origin/main)
  if [ "$behind" -eq 0 ]; then
    echo "Cogents checkout already up to date."
    return
  fi

  ahead=$(git -C "$COGENTS_DIR" rev-list --count origin/main..HEAD)
  if [ "$ahead" -gt 0 ]; then
    echo "Warning: cogents has local commits on main; skipping auto-update."
    return
  fi

  echo "Fast-forwarding cogents by $behind commit(s)..."
  git -C "$COGENTS_DIR" merge --ff-only origin/main
}

verify_cogents_layout() {
  python3 - "$COGENTS_DIR" << 'PY'
from pathlib import Path
import sys

from metta.setup.cogents_sync import empty_cogents_paths, missing_cogents_paths, missing_subagents

cogents_dir = Path(sys.argv[1])
missing = missing_cogents_paths(cogents_dir)
empty = empty_cogents_paths(cogents_dir)

if missing:
    print("Error: cogents checkout is missing required shared directories:")
    for path_name in missing:
        print(f"  - {path_name}")
if empty:
    print("Error: cogents checkout is missing discoverable shared content in:")
    for path_name in empty:
        print(f"  - {path_name}")

bad_agents = missing_subagents(cogents_dir / "skills", cogents_dir / "subagents")
if bad_agents:
    print("Warning: skills reference subagent definitions not found in cogents:")
    for agent_name in bad_agents:
        print(f"  - {agent_name}")

if missing or empty:
    raise SystemExit(1)
PY
}

link_cogents() {
  local link_rel="$1" target_subdir="$2"
  local link_parent="$REPO_ROOT/$(dirname "$link_rel")"
  mkdir -p "$link_parent"
  rm -f "$REPO_ROOT/$link_rel"
  local rel
  rel=$(python3 -c "import os.path; print(os.path.relpath('$COGENTS_DIR', '$link_parent'))")
  ln -s "$rel/$target_subdir" "$REPO_ROOT/$link_rel"
  echo "  $link_rel -> $rel/$target_subdir"
}

if [ ! -d "$COGENTS_DIR/.git" ]; then
  echo "Cloning cogents into $COGENTS_DIR..."
  echo "Using GitHub SSH auth from your local account (must have Metta-AI access)."
  git clone "$COGENTS_REPO" "$COGENTS_DIR"
fi

update_existing_checkout

for target in .claude/skills .codex/skills .cursor/skills; do
  link_cogents "$target" skills
done

for target in .claude/agents .codex/agents .cursor/agents .agent/subagents; do
  link_cogents "$target" subagents
done

link_cogents .codex/resources prompts
link_cogents .agent/prompts prompts

verify_cogents_layout

echo ""
echo "Done. Cogents is at $COGENTS_DIR"
