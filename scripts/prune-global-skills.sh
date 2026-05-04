#!/usr/bin/env bash
# Prune stale flat skill symlinks from global Claude/Codex skill directories.
#
# By default this is a dry run. Pass --apply to unlink:
#   - broken skill symlinks
#   - flat pr.* and st.* symlinks, which are supplied by softmax-plugins now

set -euo pipefail

APPLY=false
for arg in "$@"; do
  case "$arg" in
    --apply)
      APPLY=true
      ;;
    *)
      echo "Unknown arg: $arg" >&2
      exit 1
      ;;
  esac
done

TARGETS=(
  "${CODEX_SKILLS_DIR:-$HOME/.codex/skills}"
  "${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
)

should_prune() {
  local path="$1" name="$2"
  if [ ! -e "$path" ]; then
    return 0
  fi
  case "$name" in
    pr.* | st.*)
      return 0
      ;;
  esac
  return 1
}

count=0
for target_dir in "${TARGETS[@]}"; do
  [ -d "$target_dir" ] || continue
  while IFS= read -r path; do
    name=$(basename "$path")
    [ "$name" = ".system" ] && continue
    [ -L "$path" ] || continue
    if should_prune "$path" "$name"; then
      if $APPLY; then
        rm "$path"
        echo "Removed $path"
      else
        echo "Would remove $path -> $(readlink "$path")"
      fi
      count=$((count + 1))
    fi
  done < <(find "$target_dir" -mindepth 1 -maxdepth 1 -print | sort)
done

if $APPLY; then
  echo "Removed $count stale global skill symlink(s)."
else
  echo "Would remove $count stale global skill symlink(s). Re-run with --apply to prune."
fi
