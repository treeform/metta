"""Repository rule that exposes the flake's `.#pyenv` to bazel.

Runs `nix build .#pyenv` and emits one `py_library` per Python distribution
in the resulting venv (plus a `:pyenv` aggregate). Per-distribution targets
let downstream actions key on only the distributions they actually use,
instead of the previous "every name aliases to a single whole-venv target".
"""

_BUILD_HEADER = """\
load("@rules_python//python:defs.bzl", "py_library")
"""

_DIST_TEMPLATE = """\
py_library(
    name = "{name}",
    srcs = glob([{src_globs}], allow_empty = True),
    data = glob([{data_globs}], exclude = ["**/*.py", "**/__pycache__/**"], allow_empty = True),
    imports = ["pyenv/lib/python3.12/site-packages"],
    visibility = ["//visibility:public"],
    deps = [{deps}],
)
"""

_AGGREGATE = """\
py_library(name = "pyenv", visibility = ["//visibility:public"], deps = [{deps}])
"""

_SP = "pyenv/lib/python3.12/site-packages/"

# Hand-maintained against flake.nix's mkVirtualEnv composition. Per-member,
# only files that actually feed the wheel build need watching: pyproject.toml
# and the source tree (uv2nix consumes those into the venv).
_MEMBERS = [
    "app_backend",
    "common",
    "external-envs/popgym",
    "packages/cogamer",
    "packages/cogamer-api",
    "packages/cogames",
    "packages/gitta",
    "packages/metta-cli-lint",
    "packages/mettagrid",
    "packages/pufferlib-core",
    "packages/softmax-cli",
    "packages/softmax-common",
    "packages/wt",
    "replay_analysis",
]

def _fmt(items):
    return ", ".join(['"{}"'.format(s) for s in items])

def _impl(rctx):
    root = str(rctx.workspace_root)
    for f in ["flake.nix", "flake.lock", "uv.lock", "pyproject.toml"]:
        rctx.watch(rctx.path(root + "/" + f))
    for m in _MEMBERS:
        for sub in ["pyproject.toml", "src", "python/src"]:
            p = rctx.path(root + "/" + m + "/" + sub)
            if p.exists:
                (rctx.watch if sub == "pyproject.toml" else rctx.watch_tree)(p)

    env = {k: v for k, v in rctx.os.environ.items() if k in (
        "NIX_LD", "NIX_LD_LIBRARY_PATH", "LD_LIBRARY_PATH", "HOME", "PATH",
    )}

    nb = rctx.execute(["nix", "build", "--no-link", "--print-out-paths", root + "#pyenv"], environment = env)
    if nb.return_code != 0:
        fail("nix build .#pyenv failed:\n" + nb.stderr)
    venv = nb.stdout.strip()
    rctx.symlink(venv, "pyenv")

    info = rctx.execute(
        ["python3", str(rctx.path(rctx.attr._introspect)), venv + "/lib/python3.12/site-packages"],
        environment = env,
    )
    if info.return_code != 0:
        fail("pyenv_introspect failed:\n" + info.stderr)
    dists = json.decode(info.stdout)
    valid = {d["normalized"]: True for d in dists}

    entries = []
    for d in dists:
        norm = d["normalized"]
        # Globs respect sub-package boundaries (the @pyenv venv has e.g.
        # torchgen/packaged/autograd/BUILD.bazel that creates one); explicit
        # file lists past those boundaries are rejected at analysis time, so
        # globs are the right shape regardless of how we computed dirs/files.
        src_globs = [_SP + d_ + "/**/*.py" for d_ in d["dirs"]]
        src_globs += [_SP + f for f in d["files"] if f.endswith(".py")]
        data_globs = [_SP + d_ + "/**" for d_ in d["dirs"]]
        data_globs += [_SP + f for f in d["files"] if not f.endswith(".py")]
        deps = [":" + dep for dep in d["deps"] if dep in valid and dep != norm]
        entries.append(_DIST_TEMPLATE.format(
            name = norm,
            src_globs = _fmt(src_globs),
            data_globs = _fmt(data_globs),
            deps = _fmt(deps),
        ))
    entries.append(_AGGREGATE.format(deps = _fmt([":" + d["normalized"] for d in dists])))

    rctx.file("BUILD.bazel", _BUILD_HEADER + "\n" + "".join(entries))

pyenv_repo = repository_rule(
    implementation = _impl,
    # `local = True` keeps this rule out of bazel's repository_cache (which
    # has cross-machine assumptions); the actual re-run trigger is the
    # `watch`/`watch_tree` invalidation set up in `_impl`.
    local = True,
    attrs = {
        "_introspect": attr.label(default = "//nix:pyenv_introspect.py", allow_single_file = True),
    },
)

def _ext_impl(_ctx):
    pyenv_repo(name = "pyenv")

pyenv = module_extension(implementation = _ext_impl)
