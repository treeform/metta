"""Bazel pytest runner. Invokes pytest on the test files passed as arguments."""

import atexit
import os
import shutil
import subprocess
import sys

import pytest

# Rootless container engines drop image layers under $HOME at well-known
# paths. Listed once here so the cleanup handles podman, docker-rootless,
# and buildah without per-test opt-in.
_ROOTLESS_STORAGE_SUBPATHS = (
    os.path.join(".local", "share", "containers"),  # podman, buildah
    os.path.join(".local", "share", "docker"),  # rootless docker (rootlesskit)
)


def _purge_rootless_container_storage() -> None:
    """Delete any rootless container storage the test left under $HOME.

    Bazel sets $HOME to a per-test tmp dir under execroot/_main/_tmp/<hash>/
    for hermeticity. Tests that spawn rootless podman/docker containers
    (some cogames CLI tests do, transitively, via testcontainers) drop
    their image layers there. Those layers are UID-mapped through the
    user's subuid range — files inside belong to UIDs the calling user
    can't chmod or rm, leaving bazel unable to prepare the symlink forest
    on the *next* invocation with `Operation not permitted` from
    fchmodat.

    Fix: after pytest exits but before the test process does, rm the
    storage trees from inside a user namespace where the subuid range
    is mapped cleanly. Uses `unshare -U -r --map-auto` from util-linux
    (>= 2.39); /etc/subuid + /etc/subgid need to be set up for the
    calling user, which any rootless container engine already requires.

    No-op on macOS (rootless container engines run in a VM there;
    storage isn't on the host filesystem) and when no storage exists.
    """
    home = os.environ.get("HOME")
    if not home:
        return
    for subpath in _ROOTLESS_STORAGE_SUBPATHS:
        path = os.path.join(home, subpath)
        if not os.path.isdir(path):
            continue
        # Plain rm first — clears any non-UID-mapped files cheaply
        # without spawning a subprocess.
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.isdir(path):
            continue
        if shutil.which("unshare"):
            subprocess.run(
                ["unshare", "-U", "-r", "--map-auto", "--", "rm", "-rf", path],
                check=False,
                capture_output=True,
            )
            if not os.path.isdir(path):
                continue
        # Storage survived. Don't fail the test process — that masks
        # the real test result. Just warn; the next bazel invocation
        # will surface the symlink-forest error.
        sys.stderr.write(
            "warning: rootless container storage at {0} survived cleanup; "
            "next bazel invocation may fail to prepare the symlink forest. "
            "Manual recovery: `unshare -U -r --map-auto -- rm -rf {0}`.\n".format(path)
        )


atexit.register(_purge_rootless_container_storage)
sys.exit(pytest.main(["-xvs"] + sys.argv[1:]))
