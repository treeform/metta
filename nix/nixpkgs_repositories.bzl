"""Nix-provided CC toolchain for Bazel.

The CC toolchain comes from Nix (fixes libstdc++ on NixOS).
The Python toolchain itself comes from rules_python (rules_nixpkgs_python's
nixpkgs_python_configure uses deprecated py_runtime_pair, incompatible with Bazel 9).
Python-package sources are added on top of this foundation by downstream branches.
"""

load("@rules_nixpkgs_core//:nixpkgs.bzl", "nixpkgs_local_repository")
load("@rules_nixpkgs_cc//:cc.bzl", "nixpkgs_cc_configure")

def nixpkgs_repositories(*, bzlmod):
    nixpkgs_local_repository(
        name = "nixpkgs",
        nix_file = "//nix:nixpkgs.nix",
        nix_file_deps = ["//:flake.lock"],
    )

    # CC toolchain from Nix — fixes libstdc++ issues on NixOS
    nixpkgs_cc_configure(
        name = "nixpkgs_config_cc",
        repository = "@nixpkgs",
        register = not bzlmod,
    )
