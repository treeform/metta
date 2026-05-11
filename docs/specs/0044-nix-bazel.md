# Build Metta with nix and bazel

> **Status:** Approved  **Author:** Malcolm Handley **Created:** 2026-05-08

## Summary

This will enable us to work faster, in more trees by:
- Reducing out-of-tree impact from building and running code in a tree
- Caching build products between trees and between computers

## Problem

- metta/install.sh installs lots of stuff on the computer that runs it. A lot of this goes outside the source tree. If you have multiple source trees with different versions of the code, they may fight/break things
- We have several build systems in use in the metta repo and probably more in other repos. None of these build systems cache build products between source trees, let alone between computers

## Solution

### Nix
Nix is a pure-functional package manager. When packages are fetched, they are installed in /nix/store/<hash>-<name>-<version>. From there, packages can be added to your shell or otherwise enabled. Thus, for example, there’s no problem if two trees disagree about the version of a package that they want. Both versions can be installed in /nix/store, and different shells can have whichever version they want in their path

The easiest way to use nix to provide packages for a tree is:
- Add flake.nix/flake.lock to a git repo, describing which packages are required. (This is already there in many of our repos.)
- Install direnv on your computer
- Add a .envrc file to the source tree that says “use flake”. For extra fun, also set any environment variables that you want

Once everyone is using nix to install dependencies, we can move things out of metta/install.sh into metta/flake.nix

### Bazel

To share build products between trees, and especially between computers, we need reliable dependencies. Reliable dependencies require hermetic builds (ie, when a package is built, it can only see the packages that it says that it depends on). Without these, we can’t be sure that we’ll rebuild a package when we need to. It appears that bazel is the only build system with hermetic builds, remote caching and support for building many languages. Also, we already use bazel somewhat

Bazel’s remote caching is vastly better than what github provides:
- With github: you generate a cache key (lots of guess work and tradeoffs) and then copy a large cache to the build server. You typically get a lot of stuff that you don’t want. After building, you copy the old and new build products back to the cache server
- With bazel remote caching: bazel determines which build products (identified by hash) it is missing and pulls in any that the cache has. It doesn’t matter if they were built on a different branch, and it doesn’t depend on how we form the cache key. As the build progresses, new build products are sent back to cache

Before this work started, Metta already used bazel to build some C++ code as well as to test app_backend. App_backend is configured to use a remote build cache (provided by buildbuddy.io)

## Goals

- [ ] A tree can be built without impact outside the tree
- [ ] CI and local builds are fast (how fast?) because they are cached and the cachese are shared (written by CI, read by everyone)

## Non-Goals

- Running Metta's binaries withon impact outside the tree
- Running ./install.sh without impact outside the tree. But install.sh will not be required to build the code

## Design

We'll have claude add bazel coverage to packages in chunks. When those packages need more software installed on the host, we'll add that to the nix flake. We'll have claude investigate the cache hit rate of CI builds and look for causes of excessive cache misses

We'll use buildbuddy.io for bazel caching for now, because it has a nice UI. WE may switch to just S3 buckets or similar in the future

## Execution status

Done (from checks.yml):
```
            //app_backend/...
            //packages/cogames/...
            //packages/gitta/...
            //packages/metta-cli-lint/...
            //packages/softmax-cli/...
            //packages/softmax-common/...
            //packages/pufferlib-core/...
            //packages/wt/...
            //common/...
            //external-envs/popgym/...
            //replay_analysis/...
            @mettagrid//cpp/...
            @mettagrid//tests/...
```

Working on: adding bazel coverage for the remaining python packages.
Known blockers for the workspace members not yet covered:
- `packages/doxascope` is missing from `uv.lock` (`uv lock` fails because
  unrelated workspace state references `cortexcore==0.1.9`, which no
  longer exists). Fix the lock state, then add `doxascope` to `mkVirtualEnv`
  in `flake.nix` and write the BUILD.bazel.
- `mcp_servers/pr_similarity` imports `metta.tools.pr_similarity` from the
  root `metta/` tree (also bazel-ignored) and pulls in `google-genai`
  which isn't otherwise in the pyenv composition. Bring it into bazel
  together with the `metta/` tree.
- The larger workspace members (`agent`, `chatprop`, `cogames-agents`,
  `cogames-rl-researcher`, `packages/cogamer*`, `packages/glp`,
  `tools/maze-navigator`) are still bazel-ignored.

Upcoming: adding bazel coverage for non-python packages
