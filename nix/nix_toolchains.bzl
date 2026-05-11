"""Module extensions that register Nix-provided toolchains for Node.js and SWC."""

# ── Node.js ──────────────────────────────────────────────────────────────────

def _nix_node_repo_impl(repository_ctx):
    node_path = repository_ctx.which("node")
    if not node_path:
        fail("Could not find 'node' on PATH. Are you inside 'nix develop'?")

    npm_path = repository_ctx.which("npm")

    repository_ctx.symlink(node_path, "node")
    if npm_path:
        repository_ctx.symlink(npm_path, "npm")

    repository_ctx.file("BUILD.bazel", """
load("@rules_nodejs//nodejs:toolchain.bzl", "nodejs_toolchain")

nodejs_toolchain(
    name = "toolchain",
    node = ":node",
    {npm}
    visibility = ["//visibility:public"],
)

toolchain(
    name = "nix_nodejs",
    exec_compatible_with = [
        "@platforms//os:linux",
        "@platforms//cpu:x86_64",
    ],
    toolchain = ":toolchain",
    toolchain_type = "@rules_nodejs//nodejs:toolchain_type",
)

toolchain(
    name = "nix_nodejs_runtime",
    target_compatible_with = [
        "@platforms//os:linux",
        "@platforms//cpu:x86_64",
    ],
    toolchain = ":toolchain",
    toolchain_type = "@rules_nodejs//nodejs:runtime_toolchain_type",
)
""".format(npm = 'npm = ":npm",' if npm_path else ""))

_nix_node_repo = repository_rule(
    implementation = _nix_node_repo_impl,
    environ = ["PATH"],
    local = True,
)

def _nix_node_extension_impl(module_ctx):
    _nix_node_repo(name = "nix_node")

nix_node = module_extension(
    implementation = _nix_node_extension_impl,
)

# ── SWC ──────────────────────────────────────────────────────────────────────

def _nix_swc_repo_impl(repository_ctx):
    swc_path = repository_ctx.which("swc")
    if not swc_path:
        fail("Could not find 'swc' on PATH. Are you inside 'nix develop'?")

    repository_ctx.symlink(swc_path, "swc")

    repository_ctx.file("BUILD.bazel", """
load("@aspect_rules_swc//swc:toolchain.bzl", "swc_toolchain")

swc_toolchain(
    name = "toolchain",
    target_tool = ":swc",
    visibility = ["//visibility:public"],
)

toolchain(
    name = "nix_swc",
    exec_compatible_with = [
        "@platforms//os:linux",
        "@platforms//cpu:x86_64",
    ],
    toolchain = ":toolchain",
    toolchain_type = "@aspect_rules_swc//swc:toolchain_type",
)
""")

_nix_swc_repo = repository_rule(
    implementation = _nix_swc_repo_impl,
    environ = ["PATH"],
    local = True,
)

def _nix_swc_extension_impl(module_ctx):
    _nix_swc_repo(name = "nix_swc")

nix_swc = module_extension(
    implementation = _nix_swc_extension_impl,
)
