{
  description = "Metta development environment";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-25.11";
    nixpkgs-unstable.url = "github:NixOS/nixpkgs/nixos-unstable";

    # uv2nix + siblings, for producing Python envs directly from uv.lock.
    # Currently used to build the app_backend Python closure as an experiment.
    pyproject-nix = {
      url = "github:pyproject-nix/pyproject.nix";
      inputs.nixpkgs.follows = "nixpkgs-unstable";
    };
    uv2nix = {
      url = "github:pyproject-nix/uv2nix";
      inputs.pyproject-nix.follows = "pyproject-nix";
      inputs.nixpkgs.follows = "nixpkgs-unstable";
    };
    pyproject-build-systems = {
      url = "github:pyproject-nix/build-system-pkgs";
      inputs.pyproject-nix.follows = "pyproject-nix";
      inputs.uv2nix.follows = "uv2nix";
      inputs.nixpkgs.follows = "nixpkgs-unstable";
    };
  };

  outputs = { self, nixpkgs, nixpkgs-unstable, pyproject-nix, uv2nix, pyproject-build-systems, ... }:
    let
      supportedSystems = [ "x86_64-linux" "aarch64-linux" "aarch64-darwin" ];
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;

      nimbyRelease = {
        x86_64-linux   = { suffix = "Linux-X64";   hash = "sha256-jh5cJ2nGV/WZ+xXcTu8b2GHN7omMYpPSpi3zAML2VMU="; };
        aarch64-linux  = { suffix = "Linux-ARM64"; hash = "sha256-MJWc9sCCZlS3jC2RgNOQspma0/wtXX5pt4AoUZ7kjKk="; };
        aarch64-darwin = { suffix = "macOS-ARM64"; hash = "sha256-JDGFj9jjksALrvvrHOwaFzR3V1lBRkFHU5gzyLm2sCw="; };
      };

    in
    {
      devShells = forAllSystems (system:
        let
          pkgs = import nixpkgs {
            inherit system;
            config.allowUnfree = true;
          };
          unstable = import nixpkgs-unstable {
            inherit system;
            config.allowUnfree = true;
          };
          mettaPython = unstable.python312;
          isLinux = pkgs.lib.hasSuffix "linux" system;
          isDarwin = pkgs.lib.hasSuffix "darwin" system;
          nimbyInfo = nimbyRelease.${system};
          nimby = pkgs.stdenv.mkDerivation {
            pname = "nimby";
            version = "0.1.26";
            src = pkgs.fetchurl {
              url = "https://github.com/treeform/nimby/releases/download/0.1.26/nimby-${nimbyInfo.suffix}";
              hash = nimbyInfo.hash;
            };
            nativeBuildInputs = pkgs.lib.optionals isLinux [ pkgs.autoPatchelfHook ];
            buildInputs = pkgs.lib.optionals isLinux [ pkgs.glibc ];
            dontUnpack = true;
            installPhase = "install -D $src $out/bin/nimby";
          };
          # Bazel 9 from nixpkgs-unstable. The packaged binary has its bundled
          # process-wrapper / linux-sandbox / etc. built against Nix-store
          # glibc, so they don't trip nix-ld at /lib64/ld-linux-x86-64.so.2
          # when launched inside Bazel actions on NixOS. This avoids the
          # patchelf-the-extracted-process-wrapper dance you'd otherwise need
          # if you stuck with the upstream prebuilt bazel binary.
          # (See https://github.com/NixOS/nixpkgs/pull/512177.)
          bazel = unstable.bazel_9;
          # Dynamic linker path for patchelf'ing binaries that nimby downloads.
          nixDynamicLinker = pkgs.lib.fileContents "${pkgs.stdenv.cc}/nix-support/dynamic-linker";

          # Pin uv to a version that satisfies root pyproject.toml's required-version.
          # Pinned nixpkgs-unstable currently ships uv 0.11.3; pyproject requires >=0.11.4.
          uvLinuxRelease = {
            x86_64-linux  = { triple = "x86_64-unknown-linux-gnu";  hash = "sha256-Evmhkrsy1wRwqiLL0qGT0TI6P1j2rF+eOGaqynYMmMY="; };
            aarch64-linux = { triple = "aarch64-unknown-linux-gnu"; hash = "sha256-9aqRu6C5jYWk5SYuKEf5qyJzx1T2N03/YrN+8Yxlouc="; };
          };
          uvLatest =
            if isLinux
            then let info = uvLinuxRelease.${system}; in pkgs.stdenv.mkDerivation {
              pname = "uv";
              version = "0.11.4";
              src = pkgs.fetchurl {
                url = "https://github.com/astral-sh/uv/releases/download/0.11.4/uv-${info.triple}.tar.gz";
                hash = info.hash;
              };
              nativeBuildInputs = [ pkgs.autoPatchelfHook ];
              buildInputs = [ pkgs.stdenv.cc.cc.lib pkgs.zlib ];
              installPhase = ''
                mkdir -p $out/bin
                install -m755 uv uvx $out/bin/
              '';
            }
            else unstable.uv;

          linuxPackages = with pkgs; [
            unstable.emscripten
            xorg.libX11
            xorg.libXext
            xorg.libXcursor
            libGL
            openal
            udev
            libevdev
          ];
        in
        {
          default = pkgs.mkShell {
            name = "metta-dev";

            buildInputs = with pkgs; [
              mettaPython
              uvLatest
              bazel
              stdenv.cc.cc.lib
              nodejs_22
              pnpm
              prettier
              turbo
              typescript
              # SWC transpiler for aspect_rules_swc; wrangler for Cloudflare deploys
              # (both consumed by packages/antfarm). Pulled from unstable so the
              # versions track aspect_rules_swc/wrangler upstream.
              unstable.swc
              unstable.wrangler

              argocd
              gh
              git
              git-lfs
              gnutar
              nimby
              patchelf
              curl
              zip
              zlib
              zstd

              python3Packages.jupyterlab
            ] ++ pkgs.lib.optionals isLinux linuxPackages;

            shellHook = ''
              # Prevent uv from downloading its own Python
              export UV_PYTHON="${mettaPython}/bin/python3.12"
              # Clear PYTHONPATH to avoid conflicts
              export PYTHONPATH=""

              # Set LD_LIBRARY_PATH for bazel to run properly during uv sync
              export LD_LIBRARY_PATH="${pkgs.stdenv.cc.cc.lib}/lib:''${LD_LIBRARY_PATH:-}"
            '' + pkgs.lib.optionalString isLinux ''
              # Configure nix-ld so Bazel's extracted (unpatched) helper binaries
              # can find a dynamic linker. Without this, `bazel` (in workspace
              # mode) crashes on daemonize with a nix-ld panic.
              export NIX_LD="${nixDynamicLinker}"
              export NIX_LD_LIBRARY_PATH="''${LD_LIBRARY_PATH:-}"
            '' + pkgs.lib.optionalString isLinux ''
              # Provide X/GL shared libraries for mettascope.
              export LD_LIBRARY_PATH="${pkgs.lib.makeLibraryPath [ pkgs.xorg.libX11 pkgs.xorg.libXext pkgs.xorg.libXcursor pkgs.libGL pkgs.openal pkgs.openssl pkgs.curl pkgs.udev pkgs.libevdev pkgs.zlib]}:$LD_LIBRARY_PATH"

              # Add zstd library path for PyTorch dependencies
              export LD_LIBRARY_PATH="${pkgs.zstd.out}/lib:$LD_LIBRARY_PATH"

              # Install Nim via nimby. Downloaded binaries need patchelf for nix.
              export PATH="${nimby}/bin:$HOME/.nimby/nim/bin:$PATH"
              NIM_VERSION=$(cat .nim-version)
              if ! nim --version 2>/dev/null | grep -q "Nim Compiler Version $NIM_VERSION"; then
                echo "# Installing Nim $NIM_VERSION via nimby..."
                nimby use "$NIM_VERSION"
                for bin in "$HOME"/.nimby/nim/bin/nim*; do
                  [ -f "$bin" ] && patchelf --set-interpreter "${nixDynamicLinker}" "$bin" 2>/dev/null || true
                done
              fi

              # Use a writable cache for Emscripten.
              # Emscripten default cache points to the read-only nix store, which does not work.
              export EM_CACHE="$HOME/.cache/emscripten"
              mkdir -p "$EM_CACHE"

              # Check for AMD GPU (ROCm support) by looking for /dev/kfd
              if [ -e "/dev/kfd" ]; then
                echo "# AMD GPU detected, configuring PyTorch for ROCm 6.4"
                export FORCE_CUDA=0

                # Sync everything except torch — uv would overwrite the ROCm wheel
                # with the CUDA one from the lockfile on every shell entry.
                uv sync --inexact --no-install-package torch --no-install-package pytorch-triton-rocm
                source .venv/bin/activate

                # Install ROCm PyTorch if not already present
                if python -c "import torch; print(torch.__version__)" 2>/dev/null | grep -q "rocm"; then
                  echo "# ROCm PyTorch already installed, skipping reinstall"
                else
                  echo "# Installing ROCm PyTorch..."
                  pip install --force-reinstall --extra-index-url https://download.pytorch.org/whl/rocm6.4 torch==2.9.0+rocm6.4 pytorch-triton-rocm==3.5.0
                fi
              else
                echo "# No AMD GPU detected, using default PyTorch installation"
                # Create and activate a virtual environment with uv
                uv sync
                source .venv/bin/activate
              fi
            '' + pkgs.lib.optionalString isDarwin ''
              # Install Nim via nimby (no patchelf needed on macOS).
              export PATH="${nimby}/bin:$HOME/.nimby/nim/bin:$PATH"
              NIM_VERSION=$(cat .nim-version)
              if ! nim --version 2>/dev/null | grep -q "Nim Compiler Version $NIM_VERSION"; then
                echo "# Installing Nim $NIM_VERSION via nimby..."
                nimby use "$NIM_VERSION"
              fi

              uv sync
              source .venv/bin/activate
            '' + ''
              # Forward a stable Nix PATH into Bazel actions. The sandbox
              # strips host env, so without this actions can't find node / swc
              # / bash / etc. Required by packages/antfarm's JS toolchains.
              #
              # Strip per-worktree entries ($PWD/.venv/bin, $PWD/.direnv/bin,
              # $HOME/.nimby/nim/bin) — they're absolute paths that vary
              # between worktrees and would bake into the action cache key,
              # forcing ts_project / NpmLifecycleHook / esbuild actions to
              # re-execute in every worktree. Bazel actions don't need them.
              stable_path=$(echo "$PATH" | tr ':' '\n' | grep '^/nix/store/' | tr '\n' ':' | sed 's/:$//')
              {
                echo "build --action_env=PATH=$stable_path"
                echo "build --host_action_env=PATH=$stable_path"
              } > .bazelrc.local

              echo "# Python version: $(python --version)"
              echo "# uv version: $(uv --version)"
              echo "# -------------------------------------------"
              echo "# ./tools/run.py train arena run=my_experiment evaluator.evaluate_remote=false"
              echo "# ./tools/run.py play arena policy_uri=file://./train-dir/my_experiment/checkpoints/YOUR-CHECKPOINT-HERE"
              echo "# ./tools/run.py replay arena policy_uri=file://./train-dir/my_experiment/checkpoints/YOUR-CHECKPOINT-HERE"
              echo "# -------------------------------------------"
              echo "# Jupyter commands:"
              echo "#   jupyter lab                                    # Start JupyterLab"
              echo "#   jupyter lab notebooks/colab/Cogames_Training.ipynb  # Open specific notebook"
              echo "#   jupyter notebook                               # Start classic Jupyter"
              echo "# -------------------------------------------"
            '';
          };

          # Minimal devshell for running Bazel targets across the workspace.
          # No uv sync, no nim — just the pinned bazel, a matching Python,
          # the JS toolchains that nix/nix_toolchains.bzl looks up on PATH
          # (node + swc; needed by packages/antfarm's ts_project / esbuild
          # rules), and the env forwarding Bazel needs. Used by CI and for
          # local repro:
          #   nix develop .#bazel --command bazel test //app_backend/...
          bazel = pkgs.mkShell {
            name = "metta-bazel";
            buildInputs = [ bazel mettaPython pkgs.nodejs_22 unstable.swc ];
            shellHook = ''
              export LD_LIBRARY_PATH="${pkgs.stdenv.cc.cc.lib}/lib:''${LD_LIBRARY_PATH:-}"
            '' + pkgs.lib.optionalString isLinux ''
              # Bazel spawns unpatched helper binaries; on NixOS they need
              # nix-ld to resolve /lib64/ld-linux. No-op on non-NixOS Linux.
              export NIX_LD="${nixDynamicLinker}"
              export NIX_LD_LIBRARY_PATH="''${LD_LIBRARY_PATH:-}"
            '';
          };
        });

      # ────────────────────────────────────────────────────────────────────────
      # A workspace-wide Python env built entirely via uv2nix.
      # Produced via: nix build .#pyenv
      # Consumed by Bazel as @pyenv (see nix/pyenv.bzl); not used by the devshell.
      # ────────────────────────────────────────────────────────────────────────
      packages = forAllSystems (system:
        let
          pkgs = import nixpkgs-unstable {
            inherit system;
            config.allowUnfree = true;
          };
          inherit (pkgs) lib;
          python = pkgs.python312;

          # Narrow the source we hand to uv2nix and to the mettagrid overlay
          # to the files that actually feed the wheel build. Why this matters:
          # `${./.}` and `${./packages/...}` evaluate to paths under the
          # flake's source store path, which is content-addressed against the
          # *entire* workspace (every file in the git tree). Editing any
          # file — even a README — changes that hash → every `${./...}`
          # resolves to a new path → uv2nix wheel derivations and the
          # mettagrid overlay get new hashes → @pyenv produces a new output
          # path → every action depending on @pyenv hashes a new input →
          # 100% cache miss in BuildBuddy. Empirically: a docs-only commit
          # (b6db537bb9) busted 188/188 BuildBuddy entries; even editing
          # app_backend/README.md (commit 19914882ab) busted them again.
          #
          # The member list comes from pyproject.toml so adding `[tool.uv
          # .workspace] members = [...]` automatically extends the fileset
          # — no parallel hand-maintained list to drift. Per-member, only
          # files that actually feed the wheel build are included; README,
          # BUILD.bazel, tests/, top-level docs, mettagrid's nested bazel
          # root, etc. all sit outside the hash.
          rootPyproject = builtins.fromTOML (builtins.readFile ./pyproject.toml);
          workspaceMembers = rootPyproject.tool.uv.workspace.members;

          # Per-member files at the member root that feed the wheel build.
          # README.md is included because setuptools reads it at wheel-build
          # time (via `[project] readme = "README.md"` in pyproject.toml) and
          # embeds the content into the wheel's METADATA `Description`. The
          # cogames CLI reads it back at runtime via importlib.metadata —
          # excluding README.md from the closure produces wheels with empty
          # Description and breaks `cogames docs readme`.
          memberRootFiles = [
            "pyproject.toml"
            "README.md"
            "setup.py"          # pufferlib-core et al
            "setup.cfg"
            "MANIFEST.in"
            "build_config.py"   # pufferlib-core's setup hook
            "LICENSE"
            "LICENSE.txt"
          ];
          # Per-member directories whose entire (filtered) tree is the source.
          memberRootDirs = [
            "src"     # most members
            "python"  # mettagrid stows source here
          ];

          # Always-excluded basenames anywhere in the tree. Without this,
          # __pycache__/*.pyc that get created during the build (or that
          # exist in dev workspaces) sneak into the source closure and
          # vary across runs — empirically the cause of metta-pyenv
          # producing different store paths between two CI runs at
          # different commits, even when no build-relevant file changed.
          excludeBasenames = [ "__pycache__" ".pytest_cache" ".ruff_cache" ];
          excludeSuffixes = [ ".pyc" ".pyo" ];

          # Symlink targets at member roots that `src/` references via
          # relative-path symlinks (cogames stows shared docs at the
          # package root). Setuptools follows the symlink at wheel-build
          # time and silently drops the file when the target is missing
          # from the source closure. List explicitly.
          extraIncluded = [
            "packages/cogames/MISSION.md"
            "packages/cogames/TECHNICAL_MANUAL.md"
          ];
          # The complete set of paths (relative to the workspace root)
          # whose contents should reach uv2nix.
          wantedPaths =
            [ "pyproject.toml" "uv.lock" ]
            ++ lib.concatMap (m:
              map (f: "${m}/${f}") memberRootFiles
              ++ map (d: "${m}/${d}") memberRootDirs
            ) workspaceMembers
            ++ extraIncluded;

          # Build the source via runCommand with explicit per-path copies.
          # Each `${./path}` reference evaluates to a content-addressed
          # store path containing only that path's contents — independent
          # of the broader flake source hash. This is the key to making
          # buildRelevantSrc stable across unrelated workspace edits;
          # a `builtins.path { path = ./.; filter = ... }` approach
          # empirically did not give stable results on CI even when the
          # filter excluded the changed file. (Suspected interaction with
          # how nix on the CI runner caches `builtins.path` against the
          # flake-source-store-path identity, but un-diagnosed.)
          # Copy member m's wheel-build files into $out/<dest_prefix>. Used
          # by both buildRelevantSrc (dest_prefix = "${m}/") and per-member
          # source derivations (dest_prefix = "") below.
          memberCopyScript = dest_prefix: m:
            let memberPath = ./. + "/${m}"; in
            ''
              mkdir -p $out/${dest_prefix}
            '' + lib.concatMapStringsSep "\n" (f:
              let p = memberPath + "/${f}"; in
              lib.optionalString (builtins.pathExists p) ''
                cp -r ${p} $out/${dest_prefix}${f}
              ''
            ) memberRootFiles
            + lib.concatMapStringsSep "\n" (d:
              let p = memberPath + "/${d}"; in
              lib.optionalString (builtins.pathExists p) ''
                cp -rT ${p} $out/${dest_prefix}${d}
                find $out/${dest_prefix}${d} -depth \
                  \( -name __pycache__ -o -name .pytest_cache -o -name .ruff_cache \) \
                  -exec rm -rf {} + 2>/dev/null || true
                find $out/${dest_prefix}${d} -name '*.pyc' -o -name '*.pyo' -delete 2>/dev/null || true
                # Ensure rwx so the source closure is always usable.
                chmod -R u+rwX $out/${dest_prefix}${d}
              ''
            ) memberRootDirs;

          # Per-member source as an independent derivation. uv2nix's default
          # wheel build sets `src = ${workspaceRoot}/<member>` — a sub-path
          # of a single shared derivation, so editing any member changes the
          # workspaceRoot hash and every member's wheel-input hash. By
          # overriding each wheel's `src` to its own runCommandLocal output
          # (overlay below), only the edited member's hash changes; sibling
          # wheels stay byte-stable, downstream `@pyenv//:foo` stamps stay
          # stable, and cache hit rate survives commits that touch one
          # workspace member.
          #
          # Also copy any extraIncluded path that falls under this member,
          # rooted at the member dir. cogames stows MISSION.md /
          # TECHNICAL_MANUAL.md at the package root and `src/` symlinks back
          # to them; setuptools needs the targets present at wheel-build
          # time, so they have to land inside this per-member derivation.
          perMemberSrc = m: pkgs.runCommandLocal "metta-src-${lib.replaceStrings ["/"] ["-"] m}" { }
            (memberCopyScript "" m
              + lib.concatMapStringsSep "\n" (rel:
                  let p = ./. + "/${rel}";
                      relInMember = lib.removePrefix "${m}/" rel;
                  in lib.optionalString
                       (lib.hasPrefix "${m}/" rel && builtins.pathExists p)
                       ''
                         install -D ${p} $out/${relInMember}
                       ''
                ) extraIncluded);

          # uv2nix-known package name (i.e. the [project] name from
          # pyproject.toml) for each workspace dir. Used to address the
          # right derivation in the python set when overriding `src`.
          memberPackageName = m:
            let pp = builtins.fromTOML (builtins.readFile (./. + "/${m}/pyproject.toml"));
            in pp.project.name;

          memberSourceOverlay = _final: prev: builtins.listToAttrs (map (m:
            let n = memberPackageName m; in {
              name = n;
              value = prev.${n}.overrideAttrs (_old: { src = perMemberSrc m; });
            }
          ) workspaceMembers);

          buildRelevantSrc = pkgs.runCommandLocal "metta-build-src" { } (''
            set -eu
            mkdir -p $out
            cp ${./pyproject.toml} $out/pyproject.toml
            cp ${./uv.lock} $out/uv.lock
          '' + lib.concatMapStringsSep "\n" (m: memberCopyScript "${m}/" m) workspaceMembers
            + lib.concatMapStringsSep "\n" (rel:
                let p = ./. + "/${rel}"; in
                lib.optionalString (builtins.pathExists p) ''
                  install -D ${p} $out/${rel}
                ''
              ) extraIncluded);

          workspace = uv2nix.lib.workspace.loadWorkspace {
            workspaceRoot = buildRelevantSrc;
          };

          overlay = workspace.mkPyprojectOverlay {
            sourcePreference = "wheel";
          };

          # mettagrid's uv workspace entry uses a custom build-backend (bazel_build)
          # that uv2nix can't invoke inside a Nix sandbox. Substitute the PyPI
          # wheel at the pinned version that cogames already consumes; symbol
          # surface is verified to cover every `from mettagrid.*` import in
          # app_backend (bitworld, config.{mettagrid_config,env_config,bitworld_config,
          # any_env_config}, runner.types, runner.episode_runner,
          # util.uri_resolvers.{base,schemes}, util.file).
          #
          # Pure-Python modules added after the wheel was published are overlaid
          # from the workspace source tree via mettagridSourceOverlays below.
          # Remove the overlay once a new wheel ships with those files.
          mettagridWheel = {
            x86_64-linux = {
              name = "mettagrid-0.26.13-cp312-cp312-manylinux_2_34_x86_64.whl";
              url = "https://files.pythonhosted.org/packages/62/d4/e701d60c2f8098103c06bf737d7ff5f2049a340d165c9c157d2ccd609443/mettagrid-0.26.13-cp312-cp312-manylinux_2_34_x86_64.whl";
              hash = "sha256-vRPCQ6bS6wCHVO/Xq+dqVKuBAygzRfh/3hBSaT1P6Ww=";
            };
            aarch64-linux = {
              name = "mettagrid-0.26.13-cp312-cp312-manylinux_2_34_aarch64.whl";
              url = "https://files.pythonhosted.org/packages/10/82/b9b28601cb2e2c89a0d091200750b0fe4a90b04bcc2a8fae146fe3227742/mettagrid-0.26.13-cp312-cp312-manylinux_2_34_aarch64.whl";
              hash = "sha256-ummAe/Q7O0UZBR6bMk+W78xBRJu3To3WgW33N58zZA8=";
            };
            aarch64-darwin = {
              name = "mettagrid-0.26.13-cp312-cp312-macosx_11_0_arm64.whl";
              url = "https://files.pythonhosted.org/packages/26/f0/7b65485256eed425d5c10353539ec0d455f7f7754cb46882c04e830eea8d/mettagrid-0.26.13-cp312-cp312-macosx_11_0_arm64.whl";
              hash = "sha256-QEFyoKsyc/6rX/e/2x0Mbo6tF0x1pbr6MAFgMBBgyqA=";
            };
          }.${system};

          mettagridWheelOverride = final: prev: {
            mettagrid = prev.mettagrid.overrideAttrs (_old: {
              src = pkgs.fetchurl {
                url = mettagridWheel.url;
                hash = mettagridWheel.hash;
              };
              # The wheel is the build product — skip unpack / configure / build
              # and just drop it into dist/ for pyprojectInstallPhase to pick up.
              dontUnpack = true;
              dontConfigure = true;
              dontUsePyprojectConfigure = true;
              dontUsePyprojectBuild = true;
              buildPhase = ''
                runHook preBuild
                mkdir -p dist
                # Strip the nix-store hash prefix so the filename matches PEP 427.
                cp $src dist/${mettagridWheel.name}
                runHook postBuild
              '';
              # Overlay the workspace's pure-Python source tree on top of the
              # wheel install so any module added/edited locally is visible to
              # downstream consumers without having to publish a new wheel
              # first. Compiled C extensions (mettagrid_c.so) live only in
              # the wheel — there's no .so in the source tree, so they're
              # preserved by the copy.
              #
              # Switching from a hand-curated overlay file list to a full
              # source-tree copy was a maintenance call: the curated list
              # silently dropped new modules (engine_registry, executor,
              # bitworld_runner, policy_server/, base_config, …) every time
              # mettagrid grew, breaking downstream imports until someone
              # noticed and added them to the list. Whole-tree copy makes
              # the overlay self-maintaining; the cost is copying a few MB
              # of .py files into the venv, which is negligible.
              postInstall = ''
                site=$(find $out -type d -name mettagrid -path "*/site-packages/*" | head -1)
                cp -rT ${perMemberSrc "packages/mettagrid"}/python/src/mettagrid $site
              '';
            });
          };

          # cogsguard (github.com/Metta-AI/cogame-cogsguard) declares
          # setuptools.build_meta as its build backend but forgets to list
          # setuptools in [build-system] requires. pip/uv tolerate that;
          # uv2nix's sandbox does not. Inject setuptools as a build dep.
          # Remove once cogame-cogsguard's pyproject is fixed upstream.
          cogsguardBuildDepsOverride = final: prev: {
            cogsguard = prev.cogsguard.overrideAttrs (old: {
              nativeBuildInputs = (old.nativeBuildInputs or []) ++ final.resolveBuildSystem {
                setuptools = [];
              };
            });
          };

          # NVIDIA's CUDA Python wheels cross-reference libs that live in
          # other CUDA wheels (e.g. libcusolver → libcublas) and in HPC
          # networking stacks (libmpi, libucx, libmlx5, libfabric).
          # At install time autoPatchelf can't see across separate
          # per-wheel store paths and fails on the cross-references; at
          # runtime they all live in the same site-packages and resolve
          # fine via Python's loader. The HPC libs aren't on most dev/CI
          # machines and aren't needed for our (CPU-only / non-distributed)
          # test workloads. Tell autoPatchelf to install the wheels even
          # when these deps can't be satisfied at build time.
          mkIgnoreMissing = name: _final: prev: {
            ${name} = prev.${name}.overrideAttrs (old: {
              autoPatchelfIgnoreMissingDeps = true;
            });
          };
          cudaIgnoreOverrides = lib.composeManyExtensions (map mkIgnoreMissing [
            "nvidia-cufile-cu12"
            "nvidia-cusolver-cu12"
            "nvidia-cusparse-cu12"
            "nvidia-cublas-cu12"
            "nvidia-cudnn-cu12"
            "nvidia-cufft-cu12"
            "nvidia-curand-cu12"
            "nvidia-cuda-runtime-cu12"
            "nvidia-cuda-cupti-cu12"
            "nvidia-cuda-nvrtc-cu12"
            "nvidia-nvjitlink-cu12"
            "nvidia-nccl-cu12"
            "nvidia-nvtx-cu12"
            "nvidia-nvshmem-cu12"
            "torch"
          ]);

          pythonSet =
            (pkgs.callPackage pyproject-nix.build.packages { inherit python; })
              .overrideScope (lib.composeManyExtensions [
                pyproject-build-systems.overlays.wheel
                overlay
                memberSourceOverlay
                mettagridWheelOverride
                cogsguardBuildDepsOverride
                cudaIgnoreOverrides
              ]);
          # Some wheels (notably mettagrid, which uv installs via
          # `uv pip install` rather than direct symlinking) write a
          # `uv_cache.json` file into their `.dist-info/` containing a
          # wall-clock timestamp from when uv installed the wheel. That
          # timestamp varies across rebuilds and gets included in `RECORD`'s
          # listed sha256s, making both files non-reproducible across CI
          # runners. Bazel pulls @pyenv into every Python test action's
          # input tree, so the drifting digests flip every Python test's
          # action key on every CI run — even on PRs that don't touch
          # Python source — destroying remote cache hit rate.
          #
          # Strip uv_cache.json and rewrite RECORD to drop its entry.
          # `mkVirtualEnv` installs wheels as symlinks into wheel store
          # paths; we replace each affected dist-info symlink with a real
          # directory of cleaned files. The rest of the venv stays
          # symlink-backed for Nix dedup.
          stripUvCacheJson = venv: pkgs.runCommandLocal "metta-pyenv" { } ''
            cp -aT ${venv} $out
            chmod -R u+w $out
            find $out -name '*.dist-info' \( -type l -o -type d \) | while read -r dist_info; do
              if [[ -L "$dist_info" ]]; then
                target=$(readlink -f "$dist_info") || continue
                [[ -f "$target/uv_cache.json" ]] || continue
                rm "$dist_info"
                cp -aT "$target" "$dist_info"
                chmod -R u+w "$dist_info"
              fi
              [[ -f "$dist_info/uv_cache.json" ]] || continue
              rm "$dist_info/uv_cache.json"
              if [[ -f "$dist_info/RECORD" ]]; then
                grep -v '/uv_cache\.json,' "$dist_info/RECORD" > "$dist_info/RECORD.tmp"
                mv "$dist_info/RECORD.tmp" "$dist_info/RECORD"
              fi
            done
          '';
        in
        {
          pyenv = stripUvCacheJson (pythonSet.mkVirtualEnv "metta-pyenv-raw" {
            # metta-app-backend's `test` extra brings in app_backend itself
            # plus cogames, gitta, metta-common, mettagrid (workspace members
            # via [tool.uv.sources]) and the external test deps (pytest,
            # pytest-asyncio, etc.).
            metta-app-backend = [ "test" ];
            # cogames `[test]` extra implies `[neural]`, which pulls in torch,
            # einops, pufferlib-core, mettagrid[train] — needed for the
            # cogames BUILD targets and pufferlib-core targets.
            cogames = [ "test" ];
            # Standalone publishable workspace members. They're already
            # included transitively, but listing explicitly makes the
            # dependency from the venv to each package surface in flake.lock
            # so uv2nix knows to build them from source.
            gitta = [ ];
            metta-common = [ ];
            pufferlib-core = [ ];
            softmax-cli = [ ];
            # Workspace members with bazel coverage that aren't pulled in by
            # any of the [test] extras above. Listing them surfaces their
            # runtime deps in @pyenv so the bazel py_library targets can
            # resolve them. doxascope is intentionally absent: it's missing
            # from uv.lock (uv lock currently fails because of unrelated
            # workspace state) and pulls in pandas/sklearn/matplotlib that
            # aren't otherwise needed — bring it in once uv.lock is fixed.
            cogamer = [ "test" ];
            cogamer-api = [ ];
            metta-cli-lint = [ ];
            metta-popgym = [ ];
            metta-replay-analysis = [ ];
            softmax-common = [ ];
            softmax-wt = [ ];
          });
        }
      );
    };
}
