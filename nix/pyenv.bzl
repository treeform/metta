"""Repository rule that exposes the flake's `pyenv` to Bazel.

Invokes `nix build .#pyenv` against the repo's flake (which wires uv2nix into
the workspace's Python closure) and symlinks the resulting venv into an
external repo as `@pyenv`. Downstream Bazel targets can depend on
`@pyenv//:pyenv` to pick up the entire venv on sys.path, or per-package
aliases like `@pyenv//:fastapi` to declare individual deps.

The per-package targets are aliases to `:pyenv` for now — bazel still pulls
the whole venv at build time. The point is the BUILD-file API surface:
deps lists mirror leaf pyproject.toml `dependencies = [...]`. A future swap
to truly per-package targets (rules_python + pip.parse, or a uv2nix-native
per-package layout) becomes a search-and-replace of the `actual` field
rather than every callsite.
"""

_BUILD_HEADER = """\
load("@rules_python//python:defs.bzl", "py_library")

# Site-packages from the uv2nix-produced venv. Depending on this target puts
# every package in the workspace's resolved closure on sys.path at runtime.
#
# `venv_path.txt` is a stamp file written by the repository rule containing
# the realized nix-store path of the venv. It exists for cache invalidation:
# the rest of the venv content lives behind the `pyenv` symlink, and bazel's
# skyframe layer over external repos doesn't reliably propagate symlink-target
# changes to action-input hashing. When the source closure changes → nix
# produces a new venv path → the rule rewrites venv_path.txt → its content
# hash changes → every action depending on @pyenv//:pyenv recomputes its key
# → cross-venv cache collisions become impossible (matters most for the
# disk cache and BuildBuddy remote cache).
py_library(
    name = "pyenv",
    srcs = glob(
        ["pyenv/lib/python3.12/site-packages/**/*.py"],
        allow_empty = True,
    ),
    data = ["venv_path.txt"] + glob(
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

_ALIAS_TEMPLATE = """\
alias(name = "{name}", actual = ":pyenv", visibility = ["//visibility:public"])
"""

# Reserved bazel target names we never emit as aliases (would shadow :pyenv
# or collide with toplevel venv layout).
_RESERVED = {"pyenv": True, "bin": True, "lib": True, "share": True, "etc": True, "include": True}

def _normalize(name):
    """PyPI distribution names → bazel target names: lowercase + s/[-.]/_/g."""
    return name.lower().replace("-", "_").replace(".", "_")

def _list_distributions(repository_ctx, site_packages_path):
    """Return sorted distribution names from *.dist-info dirs.

    `<Name>-<Version>.dist-info` is the PEP 376 install record; it's the
    canonical source for the distribution name. Listing dist-info dirs is
    more precise than `ls site-packages` because some distributions install
    multiple top-level packages (or no top-level dir at all, just modules).
    """
    result = repository_ctx.execute(
        ["sh", "-c", "ls -1 '" + site_packages_path + "' 2>/dev/null | grep '\\.dist-info$' || true"],
    )
    if result.return_code != 0:
        return []
    names = []
    for line in result.stdout.splitlines():
        if not line.endswith(".dist-info"):
            continue
        stem = line[:-len(".dist-info")]
        # PEP 440 normalizes versions, but distribution names can contain
        # hyphens. Split on the rightmost `-` to separate name from version.
        idx = stem.rfind("-")
        if idx <= 0:
            continue
        names.append(stem[:idx])
    return sorted({n: True for n in names}.keys())

def _impl(repository_ctx):
    workspace_root = str(repository_ctx.workspace_root)

    # Re-fetch when files that shape the closure change. Without this, the
    # symlink to the nix-store output path goes stale after a flake bump and
    # Bazel keeps serving the old venv until the external repo is wiped.
    for path in ["flake.nix", "flake.lock", "uv.lock"]:
        repository_ctx.watch(repository_ctx.path(workspace_root + "/" + path))

    # Workspace source changes (e.g. editing a .py file in cogames or
    # bumping a pyproject.toml dep) feed into the venv's nix derivation
    # via uv2nix. If we don't watch those, bazel won't re-run this rule
    # when they change, the symlink stays pointing at the old nix-store
    # path, and downstream actions hash stale inputs — poisoning the
    # disk cache and (worse) the BuildBuddy remote cache with action
    # results that don't match the current source.
    #
    # `watch_tree` recursively tracks each workspace member that's actually
    # composed into `.#pyenv` (see `mkVirtualEnv` in flake.nix). Members not
    # in the venv don't affect bazel's view, so watching them is wasted stat
    # work on every build — bazel must walk every tracked file before it can
    # decide the @pyenv repo is up to date.
    #
    # NOTE: this list is hand-maintained against flake.nix's mkVirtualEnv
    # composition. Adding a member there means adding it here. Missing
    # entries don't break correctness immediately (the root pyproject.toml
    # is watched, so the first add gets caught), but subsequent source edits
    # to the new member won't trigger venv rebuilds until it's listed.
    # Existence is checked at runtime so stale entries silently no-op.
    #
    # `packages/mettagrid` deliberately isn't watched as a tree — it
    # contains a nested bazel root with `.bazel_output/...` whose entries
    # cycle back into bazel state and break analysis. Its `python/src/`
    # source dir is watched instead.
    _PYENV_SRC_DIRS = [
        "app_backend/src",
        "common/src",
        "packages/cogames/src",
        "packages/gitta/src",
        "packages/mettagrid/python/src",
        "packages/pufferlib-core/src",
        "packages/softmax-cli/src",
    ]
    _PYENV_PYPROJECTS = [
        "app_backend/pyproject.toml",
        "common/pyproject.toml",
        "packages/cogames/pyproject.toml",
        "packages/gitta/pyproject.toml",
        "packages/mettagrid/pyproject.toml",
        "packages/pufferlib-core/pyproject.toml",
        "packages/softmax-cli/pyproject.toml",
        "pyproject.toml",  # root: workspace member list lives here
    ]
    for rel in _PYENV_SRC_DIRS:
        path = repository_ctx.path(workspace_root + "/" + rel)
        if path.exists:
            repository_ctx.watch_tree(path)
    for rel in _PYENV_PYPROJECTS:
        path = repository_ctx.path(workspace_root + "/" + rel)
        if path.exists:
            repository_ctx.watch(path)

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
            workspace_root + "#pyenv",
        ],
        environment = env,
        quiet = False,
    )
    if result.return_code != 0:
        fail("nix build .#pyenv failed:\n" + result.stderr)

    venv_path = result.stdout.strip()
    if not venv_path:
        fail("nix build produced no out-path")

    repository_ctx.symlink(venv_path, "pyenv")

    # Cache-invalidation stamp file (see _BUILD_HEADER docstring for why).
    # Content is the realized nix-store path; trailing newline keeps it a
    # well-formed text file (a few editors drop content without one).
    repository_ctx.file("venv_path.txt", venv_path + "\n")

    # Read installed distributions from the realized venv to generate one
    # alias target per package. Consumers write `deps = ["@pyenv//:fastapi"]`
    # mirroring their pyproject.toml dependencies.
    site_packages = venv_path + "/lib/python3.12/site-packages"
    distributions = _list_distributions(repository_ctx, site_packages)

    aliases = []
    seen = {}
    for dist in distributions:
        normalized = _normalize(dist)
        if normalized in _RESERVED or normalized in seen:
            continue
        seen[normalized] = True
        aliases.append(_ALIAS_TEMPLATE.format(name = normalized))

    repository_ctx.file("BUILD.bazel", _BUILD_HEADER + "\n" + "".join(aliases))

pyenv_repo = repository_rule(
    implementation = _impl,
    # The rule's re-run trigger is the `watch_tree` / `watch` invalidation
    # surface in _impl, not `local` or `configure`: empirically `local =
    # True` re-runs only on `bazel sync`, and `configure = True` only on
    # `bazel sync --configure` — neither fires on a plain `bazel test`.
    # `local = True` is kept because the rule fetches nothing remote
    # (avoids bazel's repository_cache and the cross-machine assumptions
    # that come with it).
    local = True,
    attrs = {},
)

def _ext_impl(_ctx):
    pyenv_repo(name = "pyenv")

pyenv = module_extension(implementation = _ext_impl)
