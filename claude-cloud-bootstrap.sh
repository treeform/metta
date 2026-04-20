#!/bin/sh
# Sandbox-specific bootstrap for Claude Code cloud environments.
#
# Run this INSTEAD OF ./install.sh inside a Claude Code cloud sandbox.
#
# Why this exists: the sandbox's git/GitHub egress is tunnelled through a
# local proxy that is scoped to whitelisted repos (Metta-AI/metta, etc.).
# `uv self update` calls api.github.com/repos/astral-sh/uv/releases directly
# — the proxy refuses ("repository not authorized"), and unauthenticated
# calls to api.github.com hit GitHub's 60/hr rate limit almost immediately.
#
# `./install.sh` calls `uv self update` to bring the pre-installed sandbox
# uv (currently 0.8.17) up to the version required by pyproject.toml
# (>=0.11.4), and bails out on failure. This script upgrades uv via PyPI
# (same binary, different CDN) and then hands off to the normal installer.

set -eu

cd "$(dirname "$0")"

REQUIRED_UV=$(grep -m1 'required-version' pyproject.toml | sed 's/.*>=//; s/[" ]//g')
INSTALLED_UV=$(uv --version 2> /dev/null | awk '{print $2}' || printf '0')

need_upgrade=0
if [ -z "$INSTALLED_UV" ] || [ "$INSTALLED_UV" = "0" ]; then
  need_upgrade=1
elif [ -n "$REQUIRED_UV" ] \
  && [ "$(printf '%s\n%s' "$REQUIRED_UV" "$INSTALLED_UV" | sort -V | head -n1)" = "$INSTALLED_UV" ] \
  && [ "$INSTALLED_UV" != "$REQUIRED_UV" ]; then
  need_upgrade=1
fi

if [ "$need_upgrade" = "1" ]; then
  echo "Upgrading uv from PyPI (sandbox cannot use 'uv self update')..."
  # Always pass --break-system-packages. It's a no-op on interpreters without
  # a PEP 668 EXTERNALLY-MANAGED marker (e.g. this sandbox's python3.11), and
  # required on ones that have one (e.g. python3.12 in the same image) — so
  # gating it behind a "try without, fall back" dance would be security
  # theater: either path ends at the same install. The flag name warns "you
  # might clobber system files", but with --user we write to ~/.local and the
  # uv PyPI wheel only installs a standalone binary, so there is nothing for
  # the system package manager to own.
  python3 -m pip install --user --upgrade --break-system-packages uv
  echo "uv upgraded to $(uv --version | awk '{print $2}')"
fi

# Hand off to the normal installer; pass through any args.
exec ./install.sh "$@"
