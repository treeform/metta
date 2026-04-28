"""Bzlmod extension wrapping WORKSPACE-based rules_nixpkgs repository rules."""

load("//nix:nixpkgs_repositories.bzl", "nixpkgs_repositories")

def _non_module_deps_impl(_ctx):
    nixpkgs_repositories(bzlmod = True)

non_module_deps = module_extension(
    implementation = _non_module_deps_impl,
)
