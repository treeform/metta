{
  description = "Metta development environment";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-25.11";
    nixpkgs-unstable.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs, nixpkgs-unstable, ... }:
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
              unstable.uv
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
        });
    };
}
