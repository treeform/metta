import shutil
import subprocess

from metta.setup.components.system_packages.installers.base import PackageInstaller
from metta.setup.components.system_packages.types import AptPackageConfig
from metta.setup.utils import info, warning


class AptInstaller(PackageInstaller[AptPackageConfig]):
    name = "apt"

    def __init__(self):
        self._apt_updated = False

    def is_available(self) -> bool:
        return shutil.which("apt-get") is not None

    def _get_installed_packages(self) -> list[str]:
        result = subprocess.run(["dpkg", "--get-selections"], text=True, check=True, capture_output=True)
        lines = result.stdout.strip().split("\n")
        return [line.split("\t")[0] for line in lines if "\tinstall" in line]

    def _is_package_available(self, package: str) -> bool:
        # Use "apt-cache policy" instead of "apt-cache show" because show returns
        # success for virtual/transitional packages (e.g. awscli on Ubuntu Noble)
        # that have metadata but no installable candidate.
        result = subprocess.run(["apt-cache", "policy", package], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return False
        for line in result.stdout.splitlines():
            if "Candidate:" in line and "(none)" not in line:
                return True
        return False

    def _ensure_updated(self) -> None:
        if not self._apt_updated:
            info("Updating apt package list...")
            subprocess.run(["sudo", "apt-get", "update"], check=True, capture_output=False)
            self._apt_updated = True

    def check_installed(self, packages: list[AptPackageConfig]) -> bool:
        installed = self._get_installed_packages()
        for p in packages:
            if p.name in installed:
                continue
            if p.skip_if_binary and shutil.which(p.skip_if_binary):
                continue
            return False
        return True

    def install(self, packages: list[AptPackageConfig]) -> None:
        self._ensure_updated()

        installed = self._get_installed_packages()
        to_install = []
        for p in packages:
            if p.name in installed:
                continue
            if p.skip_if_binary and shutil.which(p.skip_if_binary):
                info(f"Skipping {p.name}: {p.skip_if_binary} already on PATH")
                continue
            to_install.append(p.name)
        if not to_install:
            return

        # Some packages in deps.yaml only have brew candidates (e.g. helm, kind) or
        # exist as virtual packages with no installable candidate on certain Ubuntu
        # versions (e.g. awscli on Noble). Filter these out rather than failing the
        # entire install.
        available = [pkg for pkg in to_install if self._is_package_available(pkg)]
        skipped = set(to_install) - set(available)
        if skipped:
            warning(f"Skipping packages not available in apt: {', '.join(sorted(skipped))}")

        if available:
            info(f"Installing {', '.join(available)}...")
            result = subprocess.run(["sudo", "apt-get", "install", "-y", *available], check=False, capture_output=False)
            if result.returncode != 0:
                warning("Batch install failed, falling back to individual package installation...")
                failed = []
                for pkg in available:
                    r = subprocess.run(["sudo", "apt-get", "install", "-y", pkg], check=False, capture_output=True)
                    if r.returncode != 0:
                        failed.append(pkg)
                if failed:
                    warning(f"Failed to install: {', '.join(failed)}")
