#!/bin/bash
# Sync repo skills and subagent definitions into Claude Code and Codex directories.
# Skips any skill directory containing a .private file.
#
# Usage:
#   ./scripts/skills-sync.sh                 # Sync repo-local metta skills
#   ./scripts/skills-sync.sh --force        # Replace existing directories/links
#   ./scripts/skills-sync.sh ./.local/skills-catalog
#                                           # Sync the merged local catalog explicitly
#   ./scripts/skills-sync.sh <path>         # Sync from a specific repo root or skills directory

set -euo pipefail

FORCE=false
SOURCE_OVERRIDE=""

for arg in "$@"; do
  case "$arg" in
    --force | -f)
      FORCE=true
      ;;
    *)
      SOURCE_OVERRIDE="$arg"
      ;;
  esac
done

if [ -n "$SOURCE_OVERRIDE" ]; then
  if [ -d "$SOURCE_OVERRIDE/skills" ]; then
    SKILLS_DIR="$SOURCE_OVERRIDE/skills"
    SUBAGENTS_DIR="$SOURCE_OVERRIDE/subagents"
  else
    SKILLS_DIR="$SOURCE_OVERRIDE"
    SUBAGENTS_DIR=""
  fi
else
  REPO_ROOT=$(git rev-parse --show-toplevel 2> /dev/null || pwd)
  "$REPO_ROOT/scripts/setup-cogents.sh"
  SKILLS_DIR="$REPO_ROOT/skills"
  COGENTS_DIR="${COGENTS_PATH:-$(dirname "$REPO_ROOT")/cogents}"
  if [ -d "$COGENTS_DIR/subagents" ]; then
    SUBAGENTS_DIR="$COGENTS_DIR/subagents"
  else
    SUBAGENTS_DIR=""
  fi
fi

CLAUDE_SKILLS_DIR="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
CODEX_SKILLS_DIR="${CODEX_SKILLS_DIR:-$HOME/.codex/skills}"
CLAUDE_AGENTS_DIR="${CLAUDE_AGENTS_DIR:-$HOME/.claude/agents}"
CODEX_AGENTS_DIR="${CODEX_AGENTS_DIR:-$HOME/.codex/agents}"

mkdir -p "$CLAUDE_SKILLS_DIR" "$CODEX_SKILLS_DIR" "$CLAUDE_AGENTS_DIR" "$CODEX_AGENTS_DIR"

link_item() {
  local source_path="$1" target="$2"
  if [ -L "$target" ]; then
    rm "$target"
  elif [ -e "$target" ]; then
    if $FORCE; then
      rm -rf "$target"
    else
      echo "  Warning: $target already exists, skipping (use --force to overwrite)"
      return
    fi
  fi
  ln -s "$source_path" "$target"
}

echo "Syncing skills from $SKILLS_DIR"
if $FORCE; then
  echo "(Force mode: replacing existing entries)"
fi

SEEN_SKILLS=""
FIND_CMD=(find -L "$SKILLS_DIR" -maxdepth 4 -name "SKILL.md" -type f -print)

while IFS= read -r skill_file; do
  skill_path=$(cd "$(dirname "$skill_file")" && pwd -P)
  [ -f "$skill_path/.private" ] && continue
  skill_name=$(basename "$skill_path")

  case " $SEEN_SKILLS " in
    *" $skill_name "*)
      echo "  Warning: duplicate skill name '$skill_name' at $skill_path, skipping"
      continue
      ;;
  esac
  SEEN_SKILLS="$SEEN_SKILLS $skill_name"

  for target_dir in "$CLAUDE_SKILLS_DIR" "$CODEX_SKILLS_DIR"; do
    link_item "$skill_path" "$target_dir/$skill_name"
    echo "  Linked skill: $skill_name -> $target_dir"
  done
done < <("${FIND_CMD[@]}")

if [ -n "$SUBAGENTS_DIR" ] && [ -d "$SUBAGENTS_DIR" ]; then
  echo ""
  echo "Syncing subagent definitions from $SUBAGENTS_DIR"

  for agent_file in "$SUBAGENTS_DIR"/*.md; do
    [ -f "$agent_file" ] || continue
    agent_name=$(basename "$agent_file")
    [ "$agent_name" = "README.md" ] && continue

    for target_dir in "$CLAUDE_AGENTS_DIR" "$CODEX_AGENTS_DIR"; do
      link_item "$agent_file" "$target_dir/$agent_name"
      echo "  Linked agent: $agent_name -> $target_dir"
    done
  done
else
  echo ""
  echo "Warning: no subagents directory found; skipping subagent sync."
fi

echo ""
echo "Done! Skills and subagents are now available in Claude Code and Codex."
