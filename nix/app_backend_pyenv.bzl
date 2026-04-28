"""Repository rule that exposes the flake's `app-backend-pyenv` to Bazel.

Invokes `nix build .#app-backend-pyenv` against the repo's flake (which wires
uv2nix into the app_backend Python closure) and symlinks the resulting venv
into an external repo as `@app_backend_pyenv`. Downstream Bazel targets can
depend on `@app_backend_pyenv//:pyenv` to pick up the entire venv on sys.path.

Single-blob exposure, by design: we want to validate that a uv2nix-produced
closure can feed Bazel. Per-package granularity (@app_backend_pyenv//:fastapi
etc.) is a follow-up once we're happy with the approach.
"""

_BUILD_FILE = """\
load("@rules_python//python:defs.bzl", "py_library")

# Site-packages from the uv2nix-produced venv. Depending on this target puts
# every package in app_backend's transitive closure on sys.path at runtime.
py_library(
    name = "pyenv",
    srcs = glob(
        ["pyenv/lib/python3.12/site-packages/**/*.py"],
        allow_empty = True,
    ),
    data = glob(
        [
            "pyenv/lib/python3.12/site-packages/**/*",
            "pyenv/bin/**",
        ],
        exclude = ["**/*.py", "**/__pycache__/**"],
        allow_empty = True,
    ),
    imports = ["pyenv/lib/python3.12/site-packages"],
    visibility = ["//visibility:public"],
)
"""

def _impl(repository_ctx):
    workspace_root = str(repository_ctx.workspace_root)

    # Re-fetch when files that shape the closure change. Without this, the
    # symlink to the nix-store output path goes stale after a flake bump and
    # Bazel keeps serving the old venv until the external repo is wiped.
    for path in ["flake.nix", "flake.lock", "uv.lock"]:
        repository_ctx.watch(repository_ctx.path(workspace_root + "/" + path))

    # Forward nix-ld / library-path env so the nix subprocess can daemonize on
    # NixOS (same reason /etc/nix/nix.conf needs it for interactive use).
    env = {}
    for key in ["NIX_LD", "NIX_LD_LIBRARY_PATH", "LD_LIBRARY_PATH", "HOME", "PATH"]:
        value = repository_ctx.os.environ.get(key)
        if value:
            env[key] = value

    result = repository_ctx.execute(
        [
            "nix",
            "build",
            "--no-link",
            "--print-out-paths",
            workspace_root + "#app-backend-pyenv",
        ],
        environment = env,
        quiet = False,
    )
    if result.return_code != 0:
        fail("nix build .#app-backend-pyenv failed:\n" + result.stderr)

    venv_path = result.stdout.strip()
    if not venv_path:
        fail("nix build produced no out-path")

    repository_ctx.symlink(venv_path, "pyenv")
    repository_ctx.file("BUILD.bazel", _BUILD_FILE)

app_backend_pyenv_repo = repository_rule(
    implementation = _impl,
    # `local` makes Bazel re-run the rule on every build, so the venv stays in
    # sync if flake.nix / uv.lock change. Nix itself caches the derivation.
    # The watch() calls in _impl mark the closure-shaping files as inputs.
    local = True,
    attrs = {},
)

def _ext_impl(_ctx):
    app_backend_pyenv_repo(name = "app_backend_pyenv")

app_backend_pyenv = module_extension(implementation = _ext_impl)
