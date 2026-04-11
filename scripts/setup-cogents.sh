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
  python3 - "$REPO_ROOT" "$COGENTS_DIR" << 'PY'
from pathlib import Path
import sys

from metta.setup.cogents_sync import (
    build_skill_catalog,
    checkout_layout_problems,
    drifted_skill_names,
    skill_catalog_dir,
    skill_source_roots,
    summarize_skill_names,
)

repo_root = Path(sys.argv[1])
cogents_dir = Path(sys.argv[2])
problems = checkout_layout_problems(repo_root, cogents_dir)
if problems:
    print("Error: cogents checkout has problems:")
    for problem in problems:
        print(f"  - {problem}")
    raise SystemExit(1)

skill_roots = skill_source_roots(repo_root, cogents_dir)
build_skill_catalog(skill_roots, skill_catalog_dir(repo_root))
drifted = drifted_skill_names(skill_roots)
if drifted:
    print(
        "Warning: shadowed skill drift detected across metta/cogents. "
        f"Earlier roots win in the local catalog. Affected skills: {summarize_skill_names(drifted)}"
    )
PY
}

link_path() {
  local link_rel="$1" target_path="$2"
  local link_parent="$REPO_ROOT/$(dirname "$link_rel")"
  mkdir -p "$link_parent"
  if [ -L "$REPO_ROOT/$link_rel" ] || [ -f "$REPO_ROOT/$link_rel" ]; then
    rm -f "$REPO_ROOT/$link_rel"
  elif [ -e "$REPO_ROOT/$link_rel" ]; then
    rm -rf "$REPO_ROOT/$link_rel"
  fi
  local rel
  rel=$(python3 -c "import os.path, sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))" "$target_path" "$link_parent")
  ln -s "$rel" "$REPO_ROOT/$link_rel"
  echo "  $link_rel -> $rel"
}

if [ ! -d "$COGENTS_DIR/.git" ]; then
  echo "Cloning cogents into $COGENTS_DIR..."
  echo "Using GitHub SSH auth from your local account (must have Metta-AI access)."
  git clone "$COGENTS_REPO" "$COGENTS_DIR"
fi

update_existing_checkout
verify_cogents_layout

for target in .claude/skills .codex/skills; do
  link_path "$target" "$REPO_ROOT/skills"
done
link_path .cursor/skills "$REPO_ROOT/.local/skills-catalog"

for target in .claude/agents .codex/agents .cursor/agents .agent/subagents; do
  link_path "$target" "$COGENTS_DIR/subagents"
done

link_path .codex/resources "$COGENTS_DIR/prompts"
link_path .agent/prompts "$COGENTS_DIR/prompts"

echo ""
echo "Done. Cogents is at $COGENTS_DIR"
