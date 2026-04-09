#!/bin/sh
set -eu
PROFILE_ADDITION=""
NON_INTERACTIVE_ADDITION=""
NO_CHECK_STATUS_ADDITION=""
NO_CLEAN_ADDITION=""
INSTALL_CUDA_EXTRAS="0"
while [ $# -gt 0 ]; do
  case "$1" in
    --no-clean)
      NO_CLEAN_ADDITION="--no-clean"
      shift
      ;;
    --profile)
      if [ $# -lt 2 ]; then
        echo "Error: --profile requires an argument"
        exit 1
      fi
      PROFILE_ADDITION="--profile=$2"
      shift 2
      ;;
    --non-interactive)
      NON_INTERACTIVE_ADDITION="--non-interactive"
      shift
      ;;
    --no-check-status)
      NO_CHECK_STATUS_ADDITION="--no-check-status"
      shift
      ;;
    --with-cuda-extras)
      INSTALL_CUDA_EXTRAS="1"
      shift
      ;;
    --help | -h)
      echo "Usage: $0 [OPTIONS]"
      echo ""
      echo "This script:"
      echo "  1. Installs uv (if needed)"
      echo "  2. Syncs Python dependencies"
      echo "  3. Configures Metta for your profile"
      echo "  4. Installs components (including bootstrap deps)"
      echo ""
      echo "Options:"
      echo "  --profile PROFILE      Set user profile (external, cloud, or softmax)"
      echo "                         If not specified, runs interactive configuration"
      echo "  --non-interactive      Run in non-interactive mode (no prompts)"
      echo "  --no-clean             Skip cleaning before install"
      echo "  --no-check-status      Skip status check after installation"
      echo "  --with-cuda-extras     Install optional CUDA extras (flash-attn/causal-conv1d)"
      echo "  -h, --help             Show this help message"
      echo ""
      echo "Examples:"
      echo "  $0                     # Interactive setup"

      echo "  $0 --profile softmax   # Setup for Softmax employee"
      echo "  $0 --with-cuda-extras  # Also install flash-attn/causal-conv1d (Linux + CUDA)"
      exit 0
      ;;
    *)
      echo "Unknown option: $1"
      echo "Use '$0 --help' for usage information"
      exit 1
      ;;
  esac
done

check_cmd() {
  command -v "$1" > /dev/null 2>&1
  return $?
}

if [ "${METTA_USE_NIX:-0}" = "1" ] && [ -z "${IN_NIX_SHELL:-}" ]; then
  echo "Error: METTA_USE_NIX is set but you are not inside the Nix flake environment."
  echo "Run 'nix develop' first, then re-run ./install.sh"
  exit 1
fi

echo "Welcome to Metta!"

# Install uv if not present
if ! check_cmd uv; then
  # Detect uv binaries that exist but aren't on PATH
  for dir in "$HOME/.local/bin" "$HOME/.cargo/bin"; do
    if [ -x "$dir/uv" ]; then
      echo "uv found at $dir but it is not in your PATH."
      echo "Add this to your shell profile and re-run ./install.sh:"
      echo "  export PATH=\"$dir:\$PATH\""
      exit 1
    fi
  done

  echo "Installing uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh

  # Source env files if they exist (uv installer creates these)
  [ -f "$HOME/.local/bin/env" ] && . "$HOME/.local/bin/env"
  [ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"

  if ! check_cmd uv; then
    echo "Error: Failed to install uv. Please install it manually from https://github.com/astral-sh/uv"
    exit 1
  fi
  echo "uv installed successfully"
fi

# Upgrade uv if it doesn't meet the required-version from pyproject.toml
REQUIRED_UV=$(grep -m1 'required-version' pyproject.toml | sed 's/.*>=//; s/[" ]//g')
INSTALLED_UV=$(uv --version | awk '{print $2}')
if [ -n "$REQUIRED_UV" ] && [ "$(printf '%s\n%s' "$REQUIRED_UV" "$INSTALLED_UV" | sort -V | head -n1)" = "$INSTALLED_UV" ] && [ "$INSTALLED_UV" != "$REQUIRED_UV" ]; then
  echo "uv $INSTALLED_UV is below required $REQUIRED_UV, upgrading..."
  if ! uv self update; then
    echo "uv self update failed (uv may have been installed via a package manager)."
    echo "Please upgrade uv to >= $REQUIRED_UV manually (e.g., 'brew upgrade uv')."
    exit 1
  fi
fi

# Install bootstrap dependencies (bazel, nimby, nim, git, g++) BEFORE uv sync
# This ensures uv sync can build packages like mettagrid that require these tools
echo "Installing bootstrap dependencies..."
# Use --no-sync so we don't attempt a dependency sync before Bazel/Nim/Nimby exist
uv run --no-sync python -m metta.setup.components.system_packages.bootstrap $NON_INTERACTIVE_ADDITION

# Limit concurrent downloads to avoid saturating proxy bandwidth (default 50).
export UV_CONCURRENT_DOWNLOADS="${UV_CONCURRENT_DOWNLOADS:-8}"

uv sync
uv run python -m metta.setup.metta_cli install $PROFILE_ADDITION $NON_INTERACTIVE_ADDITION $NO_CHECK_STATUS_ADDITION $NO_CLEAN_ADDITION
if [ "$INSTALL_CUDA_EXTRAS" = "1" ]; then
  if [ "$(uname -s)" = "Linux" ]; then
    uv run python scripts/install_cuda_extras.py --quiet || true
  else
    echo "CUDA extras requested but host is not Linux; skipping."
  fi
fi

echo "\nSetup complete!\n"

if ! check_cmd metta; then
  echo "To start using metta, ensure ~/.local/bin is in your PATH:"
  echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
  echo ""
  echo "Add this to your shell profile (~/.bashrc, ~/.zshrc, etc.) to make it permanent."
fi
