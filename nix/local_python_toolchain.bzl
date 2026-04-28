"""Module extension to register a local (Nix-provided) Python as a Bazel toolchain.

On NixOS, the hermetic Python downloaded by rules_python can't execute because
it expects /lib64/ld-linux-x86-64.so.2 which doesn't exist. This extension
uses rules_python's local_runtime_repo to pick up the Nix-provided Python
from PATH and register it as a higher-priority toolchain.
"""

load(
    "@rules_python//python/local_toolchains:repos.bzl",
    "local_runtime_repo",
    "local_runtime_toolchains_repo",
)

def _local_python_impl(module_ctx):
    local_runtime_repo(
        name = "local_python_runtime",
        interpreter_path = "python3",
        on_failure = "warn",
    )

    local_runtime_toolchains_repo(
        name = "local_python_toolchains",
        runtimes = ["local_python_runtime"],
    )

local_python = module_extension(
    implementation = _local_python_impl,
)
