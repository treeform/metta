# Import nixpkgs pinned to the same revision as flake.lock (nixpkgs-unstable).
# Used by nixpkgs_local_repository in Bazel to provide <nixpkgs>.
let
  lock = builtins.fromJSON (builtins.readFile ../flake.lock);
  src = lock.nodes.nixpkgs-unstable.locked;
  nixpkgs =
    assert src.type == "github";
    fetchTarball {
      url = "https://github.com/${src.owner}/${src.repo}/archive/${src.rev}.tar.gz";
      sha256 = src.narHash;
    };
in
import nixpkgs
