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

      bazelRelease = {
        x86_64-linux   = { suffix = "linux-x86_64"; hash = "sha256-xEqT8lOYxo+QT6HRm2HTId5sDS8J3KN117wNyblChAM="; };
        aarch64-linux  = { suffix = "linux-arm64";  hash = "sha256-yrI8WdPTnF5TgvEs0Ra0dEWv3/mBNRbBiuPuiDazA38="; };
        aarch64-darwin = { suffix = "darwin-arm64"; hash = "sha256-LDzOVIpLapeipSZ3Ehh7eEtScUxKKwYT5zhrFWadeDw="; };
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
          bazelInfo = bazelRelease.${system};
          bazelJdk = pkgs.jdk21_headless;
          # Bazel's release binary is an ELF stub with an appended zip archive.
          # autoPatchelfHook corrupts the zip, so we only patch the interpreter.
          # The wrapper also sets --server_javabase so Bazel uses a nix JDK
          # instead of its embedded one (which has a hardcoded dynamic linker).
          bazel = pkgs.runCommand "bazel-9.0.0" {
            src = pkgs.fetchurl {
              url = "https://github.com/bazelbuild/bazel/releases/download/9.0.0/bazel-9.0.0-${bazelInfo.suffix}";
              hash = bazelInfo.hash;
            };
            nativeBuildInputs = pkgs.lib.optionals isLinux [ pkgs.patchelf ];
          } (''
            mkdir -p $out/bin
            install -m755 $src $out/bin/bazel-real
          '' + pkgs.lib.optionalString isLinux ''
            patchelf --set-interpreter ${nixDynamicLinker} $out/bin/bazel-real
          '' + ''
            cat > $out/bin/bazel <<'WRAPPER'
            #!/usr/bin/env bash
            exec "$0-real" --server_javabase="${bazelJdk}" "$@"
            WRAPPER
            chmod +x $out/bin/bazel
          '');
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

          # Minimal devshell for running the app_backend Bazel targets.
          # No uv sync, no nim, no node — just the pinned bazel, a matching
          # Python, and the env forwarding Bazel needs. Used by CI and for
          # local repro:
          #   nix develop .#bazel-app-backend --command bazel test //app_backend/...
          bazel-app-backend = pkgs.mkShell {
            name = "metta-bazel-app-backend";
            buildInputs = [ bazel mettaPython ];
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
      # Experimental: a Python env for app_backend built entirely via uv2nix.
      # Produced via: nix build .#app-backend-pyenv
      # Part of the Bazel + uv2nix experiment; not used by the devshell.
      # ────────────────────────────────────────────────────────────────────────
      packages = forAllSystems (system:
        let
          pkgs = import nixpkgs-unstable {
            inherit system;
            config.allowUnfree = true;
          };
          inherit (pkgs) lib;
          python = pkgs.python312;

          workspace = uv2nix.lib.workspace.loadWorkspace { workspaceRoot = ./.; };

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

          # Pure-Python config modules that exist in the workspace but not yet
          # in the published wheel.  Copied into the installed site-packages
          # after the wheel is installed.  Remove once the wheel includes them.
          mettagridSourceOverlays = [
            "bitworld.py"
            "config/env_config.py"
            "config/bitworld_config.py"
            "config/any_env_config.py"
            "config/mettagrid_config.py"
            "runner/types.py"
            "runner/episode_runner.py"
            "runner/episode_subprocess.py"
            "runner/rollout.py"
            "__init__.py"
          ];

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
              # Overlay pure-Python modules from the workspace that the wheel
              # doesn't ship yet.
              postInstall = ''
                site=$(find $out -type d -name mettagrid -path "*/site-packages/*" | head -1)
                ${lib.concatMapStringsSep "\n" (rel: ''
                  cp ${./packages/mettagrid/python/src/mettagrid/${rel}} $site/${rel}
                '') mettagridSourceOverlays}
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

          pythonSet =
            (pkgs.callPackage pyproject-nix.build.packages { inherit python; })
              .overrideScope (lib.composeManyExtensions [
                pyproject-build-systems.overlays.wheel
                overlay
                mettagridWheelOverride
                cogsguardBuildDepsOverride
              ]);
        in
        {
          app-backend-pyenv = pythonSet.mkVirtualEnv "app-backend-env" {
            metta-app-backend = [ "test" ];
          };
        }
      );
    };
}
