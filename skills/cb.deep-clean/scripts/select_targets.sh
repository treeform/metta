#!/usr/bin/env bash
set -euo pipefail

EXCLUDED='^(proto|external|node_modules|outputs|train_dir|wandb)$'

usage() {
  printf 'Usage: %s <idx> <total> | --list <total>\n' "$0" >&2
}

targets() {
  git ls-files \
    | awk -F/ 'NF > 1 && $1 !~ /^\./ {print $1}' \
    | sort -u \
    | grep -Ev "$EXCLUDED"
}

if [[ "${1:-}" == "--list" ]]; then
  if [[ $# -ne 2 || ! "$2" =~ ^[1-9][0-9]*$ ]]; then
    usage
    exit 2
  fi
  total="$2"
  targets | awk -v total="$total" '{ bucket = (NR - 1) % total; printf "%s\t%s\n", bucket, $0 }'
  exit 0
fi

if [[ $# -ne 2 || ! "$1" =~ ^[0-9]+$ || ! "$2" =~ ^[1-9][0-9]*$ ]]; then
  usage
  exit 2
fi

idx="$1"
total="$2"

if ((idx >= total)); then
  printf 'idx %s must be less than total %s\n' "$idx" "$total" >&2
  exit 2
fi

targets | awk -v idx="$idx" -v total="$total" '((NR - 1) % total) == idx { print }'
