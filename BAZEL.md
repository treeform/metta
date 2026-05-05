# Bazel

A workspace-wide Bazel build path runs alongside the default `metta dev` /
`uv` workflow. Bazel reads from a uv2nix-produced Python closure (the
`@pyenv` external repo, materialized via `nix build .#pyenv`), not from
`.venv/` — `bazel build`, `bazel test`, and `bazel run` don't require
`uv sync` or the editable venv. The `metta dev` workflow is unchanged,
still the default for day-to-day development, and still uses `.venv/`.

Bazel coverage today: `app_backend`, `common`, `cogames`, `gitta`,
`pufferlib-core`, `softmax-cli`. `mettagrid` runs from a separate bazel
root inside `packages/mettagrid/` for its C++ build; its Python source
is layered into `@pyenv` for consumers.

## Prereqs

Always run bazel from inside `nix develop` (the shellHook exports
`NIX_LD` etc., which Bazel actions inherit on NixOS). The minimal shell
for CI / scripted use is `nix develop .#bazel` — just the pinned bazel,
a matching Python, and the env forwarding bazel needs.

## Common commands

```bash
# Run all bazel-covered tests.
bazel test \
  //app_backend/... \
  //packages/cogames/... \
  //packages/gitta/... \
  //packages/softmax-cli/... \
  //packages/pufferlib-core/... \
  //common/...

# Smoke-test app_backend's full dep graph through the bazel sandbox.
bazel test //app_backend/smoke_tests:test_imports

# Build a py_binary.
bazel build //app_backend/src/metta/app_backend:server
```

`//...` won't work from the root: it would pull in
`//packages/mettagrid:mettagrid_c`, which uses internal-relative paths
(`//cpp:...`) from mettagrid's nested bazel root and fails to load in
the metta workspace. New packages getting bazel coverage need to be
added to the test command list (and the matching one in
`.github/workflows/checks.yml`).

## Adding bazel coverage to a new package

1. **Decide if it goes into `@pyenv`.** If the package is imported by
   anything else under bazel coverage (or is a published wheel that
   downstream consumers will exercise), include it in `mkVirtualEnv` in
   `flake.nix`. Then add its `src/` and `pyproject.toml` to
   `_PYENV_SRC_DIRS` / `_PYENV_PYPROJECTS` in `nix/pyenv.bzl` so source
   edits invalidate the venv correctly.

2. **Write a `BUILD.bazel` at the package root** (not inside `src/`):
   `setuptools` with `include-package-data = true` would otherwise
   bundle the BUILD file into the wheel, and the bundled BUILD turns
   the venv's `site-packages/<pkg>/` into a sub-bazel-package, which
   breaks `@pyenv`'s globbing for that package. Pattern:

   ```python
   load("@rules_python//python:defs.bzl", "py_library")

   py_library(
       name = "mypkg",
       srcs = glob(["src/mypkg/**/*.py"]),
       imports = ["src"],   # so `import mypkg` resolves
       visibility = ["//visibility:public"],
       deps = [
           # Mirrors pyproject.toml [project.dependencies].
           "@pyenv//:numpy",
           "@pyenv//:pydantic",
           # Workspace-internal deps go through their bazel targets,
           # not @pyenv, so source edits stay incremental.
           "//common:common",
       ],
   )
   ```

3. **For tests**, use the `pytest_test` macro from `//tools:pytest.bzl`:

   ```python
   load("//tools:pytest.bzl", "pytest_test")

   [
       pytest_test(
           name = test_file.removesuffix(".py"),
           srcs = [test_file] + glob(["conftest.py", "__init__.py"], allow_empty = True),
           args = [
               "--rootdir=path/to/tests",
               "--confcutdir=path/to/tests",
               "--import-mode=importlib",
               "-p", "no:importnb",
               "-o", "addopts=",
               "-o", "pythonpath=",
           ],
           deps = [
               "//path/to/pkg:mypkg",
               "@pyenv//:pytest",
           ],
       )
       for test_file in glob(["test_*.py"], allow_empty = False)
   ]
   ```

4. **Add the new path to the CI test command** in
   `.github/workflows/checks.yml`'s `bazel-tests` job.

## How it works under the hood

- **`.#pyenv` (flake output)** — uv2nix-built Python env containing the
  workspace's resolved closure. Built from `pyproject.toml` + `uv.lock`
  via `pyproject-nix` / `uv2nix`. `mettagrid` is substituted with its
  PyPI wheel because its custom `bazel_build` backend can't be invoked
  inside uv2nix's sandbox; the local source tree is layered on top of
  the wheel install (`packages/mettagrid/python/src/mettagrid/`) so
  newly-added pure-Python modules are visible without bumping the wheel
  pin. NVIDIA CUDA wheels' cross-references (libcusolver →
  libcublas, libcufile → RDMA libs, …) are whitelisted at install time
  via `autoPatchelfIgnoreMissingDeps`; they resolve at runtime from
  sibling site-packages dirs.

- **`@pyenv//:pyenv`** — the venv exposed to bazel as a single
  `py_library`. Depending on it puts every package in the closure on
  `sys.path` at runtime.

- **`@pyenv//:fastapi`, `@pyenv//:pydantic`, …** — per-package alias
  targets (one per installed dist-info, ~200 today) that BUILD files
  use to mirror leaf `pyproject.toml` `dependencies = [...]`. All
  currently alias `:pyenv`, so the whole venv is on `sys.path` regardless
  — granularity is in the API surface, not yet in the wheel layer.
  Migrating to truly per-package backing later is a search-and-replace
  of the `actual` field rather than every callsite.

- **`venv_path.txt`** — stamp file the repo rule writes alongside the
  symlink. Its content is the realized nix-store path; it's a `data`
  dep of `:pyenv`, so its hash feeds every consumer action's key. When
  the venv path changes (because source changed → nix produced a new
  closure), the stamp's hash changes and downstream cache entries
  invalidate. Without this, bazel's skyframe layer over external repos
  doesn't reliably propagate symlink-target changes to action-input
  hashing — and the BuildBuddy remote cache would serve stale results.

- **`watch_tree`** — `nix/pyenv.bzl` watches each in-`@pyenv` workspace
  member's `src/` tree + `pyproject.toml`. Bazel re-runs the rule when
  any tracked file changes, queries nix (cheap when cached), and
  rewrites the symlink + stamp. Members not in the venv are not
  watched (avoiding wasted stat work) — the watch list is hand-kept
  in sync with `mkVirtualEnv` in `flake.nix`.

## Tradeoffs

The branch deliberately picked the smallest-surface-area choice at each
fork. They aren't all obviously correct for a full long-term migration.

- **Per-package surface, single-blob backing.** Each `@pyenv//:foo`
  alias resolves to the same `py_library` that ships every package in
  the workspace closure on `sys.path`. The canonical `rules_python`
  pattern (`deps = [requirement("fastapi")]`) compiles, but
  `deps = ["@pyenv//:fastapi"]` doesn't actually exclude anything —
  there's still no way to say "this target needs fastapi but not
  wandb". In exchange we get a BUILD-file API matching the pyproject
  `dependencies = [...]` declarations, so migrating to per-package
  backing later is local to `nix/pyenv.bzl` (replace the alias with a
  filtered `py_library`) rather than every callsite.

- **`mettagrid` is the PyPI wheel + local source overlay.**
  mettagrid's uv workspace entry uses a custom `bazel_build` backend
  (shells out to Bazel to compile the C++ extension), which uv2nix
  can't invoke. We substitute the pinned PyPI wheel inside the closure
  for its compiled `mettagrid_c.so` and layer the workspace's
  pure-Python source tree on top. Bumping the wheel pin matters when
  the C++ ABI changes; pure-Python additions don't require it.

- **Two Python environments on disk.** Contributors running both
  `metta dev` and `bazel` end up with `.venv/` (editable, from
  `uv sync`) *and* `/nix/store/.../metta-pyenv` (from
  `nix build .#pyenv`). Both read the same `uv.lock` but build it via
  different mechanisms; versions should agree but the two can drift
  when one gets stale.

- **NixOS-specific plumbing.** `NIX_LD` / `NIX_LD_LIBRARY_PATH` is
  forwarded explicitly in four places: the devshell `shellHook`, the
  root `.bazelrc`, `packages/mettagrid/.bazelrc`, and `nix/pyenv.bzl`'s
  repo-rule env. Miss any one and subprocesses that resolve
  `/lib64/ld-linux` panic under nix-ld. Fine for a NixOS-friendly
  team; would need a different strategy if CI runs on a non-NixOS base
  image.

- **uv2nix is young.** Its API has shifted over the past year and
  could again. The standard-issue Bazel-Python pattern is still
  `rules_python` + `pip.parse` off a `requirements.txt`; picking
  uv2nix is a bet that the pyproject-nix ecosystem stays healthy.

## Troubleshooting

### "Module not found" when a venv-installed package is missing files

The `@pyenv` glob ignores any directory containing a sub-`BUILD.bazel`,
because that turns the dir into its own bazel package and parent globs
can't reach into it. If a workspace member's wheel ends up bundling a
`BUILD.bazel` (because setuptools' `include-package-data = true` picks
it up), you'll see imports for that package fail. Fix: keep `BUILD.bazel`
files *above* the python source tree (e.g., `packages/foo/BUILD.bazel`,
not `packages/foo/src/foo/BUILD.bazel`).

### `Operation not permitted` from bazel during symlink-forest setup

Caused by rootless container (podman / rootless docker) test detritus
left under `_tmp/<hash>/.local/share/containers/` with UID-mapped
ownership the calling user can't `chmod` or `rm`. The pytest runner
(`tools/pytest_runner.py`) cleans this up via `unshare -U -r --map-auto
-- rm -rf` automatically after each test, but if a previous run left
state behind, manual recovery:

```bash
unshare -U -r --map-auto -- rm -rf \
  ~/.cache/bazel/_bazel_*/execroot/_main/_tmp
```

### `bazel test` returns cached results that look wrong

Bazel's in-memory file-state cache can hold stale stats for files
reached through external-repo symlinks. The `venv_path.txt` stamp
(see "How it works") prevents this for `@pyenv`-affecting changes;
if you hit it for unrelated reasons, `bazel shutdown` flushes the
in-memory state. The disk and remote caches stay correct because
their action keys are content-hashed.

### Adding a package to `@pyenv` but bazel doesn't notice source edits

`_PYENV_SRC_DIRS` in `nix/pyenv.bzl` is hand-maintained against
`mkVirtualEnv` in `flake.nix`. If you added a new workspace member
to the venv composition, also add its `src/` dir and `pyproject.toml`
to the watch list, otherwise source edits won't trigger venv rebuilds.




