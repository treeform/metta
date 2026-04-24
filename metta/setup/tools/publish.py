import random
import re
import string
import subprocess
import sys
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Optional

import typer
from softmax_common.aws.secrets_manager import get_secretsmanager_secret

import gitta
from metta.common.compat_version import get_compat_version, parse_compat_version
from metta.common.util.constants import METTA_GITHUB_ORGANIZATION, METTA_GITHUB_REPO
from metta.common.util.discord import send_to_discord
from metta.common.util.fs import get_repo_root
from metta.setup.utils import error, header, info, success, warning

VERSION_PATTERN = re.compile(r"^(\d+\.\d+\.\d+(?:\.\d+)?)$")

DISCORD_CHANNEL_WEBHOOK_URL_SECRET_NAME = "discord/channel-webhook/updates"


class Package(StrEnum):
    COGAMES = "cogames"
    METTAGRID = "mettagrid"
    PUFFERLIB_CORE = "pufferlib-core"
    SOFTMAX = "softmax"


_RELEASE_WORKFLOW_URL_FOR_PACKAGE = {
    Package.COGAMES: "https://github.com/Metta-AI/metta/actions/workflows/release-cogames.yml",
    Package.METTAGRID: "https://github.com/Metta-AI/metta/actions/workflows/release-mettagrid.yml",
    Package.PUFFERLIB_CORE: "https://github.com/Metta-AI/metta/actions/workflows/release-pufferlib-core.yml",
    Package.SOFTMAX: "https://github.com/Metta-AI/metta/actions/workflows/release-softmax.yml",
}


def _package_dir_for_package(package: Package) -> str:
    if package == Package.SOFTMAX:
        return "softmax-cli"
    return package.value


def _is_working_tree_clean() -> bool:
    return not gitta.run_git("status", "--porcelain").strip()


def _is_on_main_branch() -> bool:
    return gitta.get_current_branch() == "main"


def _is_staging_area_clean() -> bool:
    # git diff --cached shows the changes staged for commit.
    # If there are no staged changes, the output will be empty.
    return not gitta.run_git("diff", "--cached").strip()


def _get_metta_repo_remote() -> str:
    matching_remote_names = [
        remote_name
        for remote_name, remote_url in gitta.get_all_remotes().items()
        if METTA_GITHUB_ORGANIZATION in remote_url and METTA_GITHUB_REPO in remote_url
    ]

    if len(matching_remote_names) == 0:
        error(f"No remote found pointing to {METTA_GITHUB_ORGANIZATION}/{METTA_GITHUB_REPO}")
        raise typer.Exit(1)
    elif len(matching_remote_names) > 1:
        error(f"Multiple remotes found pointing to {METTA_GITHUB_ORGANIZATION}/{METTA_GITHUB_REPO}")
        raise typer.Exit(1)

    return matching_remote_names[0]


def _tag_prefix_for_package(package: str, /) -> str:
    return f"{package}-v"


def _tag_name_for_package(*, package: str, version: str) -> str:
    return f"{_tag_prefix_for_package(package)}{version}"


def _get_latest_version_for_package(package: str, /) -> Optional[str]:
    tag_prefix = _tag_prefix_for_package(package)
    tags = [
        line.strip()
        for line in gitta.run_git("tag", "--list", f"{tag_prefix}*", "--sort=-v:refname").splitlines()
        if line.strip()
    ]

    if len(tags) == 0:
        return None

    latest_tag = tags[0]
    latest_version = latest_tag[len(tag_prefix) :]

    if not VERSION_PATTERN.match(latest_version):
        error(f"Latest version '{latest_version}' does not match the expected format (3-4 dot-separated integers).")
        raise typer.Exit(1)

    return latest_version


def _get_latest_version_for_compat(package: str, compat: str) -> str | None:
    tag_prefix = _tag_prefix_for_package(package)
    tags = [
        line.strip()
        for line in gitta.run_git("tag", "--list", f"{tag_prefix}{compat}.*", "--sort=-v:refname").splitlines()
        if line.strip()
    ]
    for tag in tags:
        version = tag[len(tag_prefix) :]
        if len(version.split(".")) == 3:
            return version
    return None


def _bump_last_part_of_version(version: str, /) -> str:
    parts = version.split(".")
    bumped = parts[:-1] + [str(int(parts[-1]) + 1)]
    return ".".join(bumped)


# Packages that manage their own version in pyproject.toml rather than following COMPAT_VERSION.
_SELF_VERSIONED_PACKAGES = {Package.PUFFERLIB_CORE}


def _read_pyproject_version(package: str) -> str:
    pyproject_path = Path(get_repo_root()) / "packages" / package / "pyproject.toml"
    import tomlkit  # noqa: PLC0415

    doc = tomlkit.parse(pyproject_path.read_text())
    version = doc["project"]["version"]
    if not VERSION_PATTERN.match(version):
        error(f"Version '{version}' in {pyproject_path} does not match expected format.")
        raise typer.Exit(1)
    return version


def _get_next_version(*, package: str, version_override: Optional[str]) -> str:
    tag_prefix = _tag_prefix_for_package(package)

    if version_override is not None:
        if not VERSION_PATTERN.match(version_override):
            error(
                f"Requested version '{version_override}' does not match the expected format "
                "(3-4 dot-separated integers)."
            )
            raise typer.Exit(1)
        if package not in _SELF_VERSIONED_PACKAGES:
            compat = get_compat_version()
            override_compat = parse_compat_version(version_override)
            if override_compat != compat:
                error(
                    f"Version override '{version_override}' has compat {override_compat}, "
                    f"but COMPAT_VERSION is {compat}."
                )
                raise typer.Exit(1)
        if gitta.resolve_git_ref(f"{tag_prefix}{version_override}"):
            error(f"Tag '{tag_prefix}{version_override}' already exists.")
            raise typer.Exit(1)

        return version_override

    if package in _SELF_VERSIONED_PACKAGES:
        next_version = _read_pyproject_version(package)
        if gitta.resolve_git_ref(f"{tag_prefix}{next_version}"):
            error(
                f"Tag '{tag_prefix}{next_version}' already exists. "
                f"Bump the version in packages/{package}/pyproject.toml first."
            )
            raise typer.Exit(1)
        return next_version

    compat = get_compat_version()
    latest_version = _get_latest_version_for_compat(package, compat)
    if latest_version is None:
        next_version = f"{compat}.0"
    else:
        next_version = _bump_last_part_of_version(latest_version)

    assert VERSION_PATTERN.match(next_version)
    assert not gitta.resolve_git_ref(f"{tag_prefix}{next_version}")

    return next_version


def _pin_dependency_versions(*, package: str, pins: dict[str, str], dry_run: bool) -> str | None:
    pyproject_path = Path(get_repo_root()) / "packages" / package / "pyproject.toml"
    assert pyproject_path.exists()

    content = pyproject_path.read_text()
    changed_pins: list[tuple[str, str]] = []
    for dependency, version in pins.items():
        pattern = rf'("{dependency}(?:[><=~!]+[\d.]+)?",)'
        replacement = f'"{dependency}=={version}",'
        assert re.search(pattern, content), f"Dependency {dependency} not found in {pyproject_path}"
        new_content = re.sub(pattern, replacement, content)
        if new_content == content:
            continue
        content = new_content
        changed_pins.append((dependency, version))

    if not changed_pins:
        info(f"Dependencies in {package}/pyproject.toml are already pinned to the requested versions")
        return None

    pin_summary = ", ".join(f"{dep} to {ver}" for dep, ver in changed_pins)
    first_dep, first_ver = changed_pins[0]
    suffix = "".join(random.choices(string.ascii_lowercase, k=4))
    new_branch_name = f"chore/update-{package}-{first_dep}-to-{first_ver}-{suffix}"
    new_commit_msg = f"chore: update {package} {pin_summary}"

    if dry_run:
        info(f"Would pin {pin_summary} in {package}/pyproject.toml")
        info(f"Would commit changes in new branch {new_branch_name}")
        return new_branch_name

    if not _is_staging_area_clean():
        error(f"Staging area is not clean. Can't safely write and commit changes to {package}/pyproject.toml")
        raise typer.Exit(1)

    if not typer.confirm(
        f"Okay to write changes to {package}/pyproject.toml and create branch {new_branch_name}?",
        default=True,
    ):
        error("Publishing aborted.")
        raise typer.Exit(1)

    info(f"Pinning {pin_summary} in {package}/pyproject.toml")
    pyproject_path.write_text(content)
    gitta.run_git("add", str(pyproject_path))

    info(f"Creating Graphite branch {new_branch_name}...")
    subprocess.run(
        ["gt", "create", new_branch_name, "-m", new_commit_msg, "--no-interactive", "--no-verify"],
        check=True,
    )
    success(f"Created Graphite branch {new_branch_name}.")

    return new_branch_name


def _submit_pin_branch_for_auto_merge(*, branch_name: str, dry_run: bool) -> None:
    if dry_run:
        info(f"Would submit {branch_name} with auto-merge via Graphite.")
        return

    info(f"Submitting {branch_name} with auto-merge via Graphite...")
    subprocess.run(
        ["gt", "submit", "--no-interactive", "--publish", "--merge-when-ready"],
        check=True,
    )
    success("PR created via Graphite with auto-merge enabled.")


def _create_and_push_tag_to_monorepo(*, package: str, version: str, remote: str, dry_run: bool) -> None:
    tag = _create_tag_in_monorepo(package=package, version=version, dry_run=dry_run)
    _push_tag_to_monorepo(tag=tag, remote=remote, dry_run=dry_run)


def _create_tag_in_monorepo(*, package: str, version: str, dry_run: bool) -> str:
    tag = _tag_name_for_package(package=package, version=version)

    if dry_run:
        info(f"Would create tag {tag}")
        return tag

    info(f"Tagging {package} {version}...")
    gitta.run_git("tag", "-a", tag, "-m", f"Release {package} {version}")

    return tag


def _push_tag_to_monorepo(*, tag: str, remote: str, dry_run: bool) -> None:
    if dry_run:
        info(f"Would push tag {tag} to remote {remote}")
        return

    gitta.run_git("push", remote, tag)
    success(f"Pushed tag {tag} to remote '{remote}'")


def _post_to_discord(
    package: Package,
    version: str,
    tag_name: str,
    commit: str,
    dry_run: bool,
) -> None:
    # Get webhook URL from AWS Secrets Manager.
    webhook_url = get_secretsmanager_secret(DISCORD_CHANNEL_WEBHOOK_URL_SECRET_NAME, require_exists=False)
    if not webhook_url:
        warning("Discord webhook URL not configured")
        return

    # Validate webhook URL format
    if not webhook_url.startswith("https://discord.com/api/webhooks/"):
        warning("Discord webhook URL doesn't match expected format. Skipping Discord notification.")
        return

    # Format release message
    tag_url = f"https://github.com/{METTA_GITHUB_ORGANIZATION}/{METTA_GITHUB_REPO}/releases/tag/{tag_name}"
    commit_url = f"https://github.com/{METTA_GITHUB_ORGANIZATION}/{METTA_GITHUB_REPO}/commit/{commit}"

    package_name = _package_dir_for_package(package)
    message = f"🚀 **{package_name} v{version}** releasing...\n\n"
    message += f"Tag: `{tag_name}`\n"
    message += f"Commit: [{commit[:7]}]({commit_url})\n"
    message += f"Release: [View on GitHub]({tag_url})\n"

    if release_workflow_url := _RELEASE_WORKFLOW_URL_FOR_PACKAGE.get(package):
        message += f"\n📦 [Release workflow]({release_workflow_url}) triggered — will publish to PyPI."

    if dry_run:
        info("Would post following message to Discord:")
        print(message)
        return

    # Actually post to Discord.
    info("Posting release announcement to Discord...")
    success_flag = send_to_discord(webhook_url, message, suppress_embeds=True)

    if not success_flag:
        warning("Failed to post to Discord.")
        return

    success("Posted release announcement to Discord.")


def _push_git_history_to_child_repo(*, package: str, dry_run: bool) -> None:
    dry_run_prefix = "[DRY RUN] " if dry_run else ""
    info(f"{dry_run_prefix}Pushing filtered git history for {package} to child repo...")

    cmd = [sys.executable, f"{get_repo_root()}/devops/git/push_child_repo.py", package, "-y"]
    if dry_run:
        cmd.append("--dry-run")

    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as exc:
        error(f"Failed to push to child repo: {exc}")
        raise typer.Exit(exc.returncode) from exc
    else:
        success(f"{dry_run_prefix}Pushed filtered git history for {package} to child repo.")


def _publish(
    package: Package,
    version_override: Optional[str],
    remote: str,
    push_git_history_to_child_repo: bool,
    create_and_push_tag_to_monorepo: bool,
    mettagrid_version_to_pin: Optional[str],
    softmax_version_to_pin: Optional[str],
    dry_run: bool,
    skip_git_checks: bool,
    require_main_branch: bool = True,
) -> str | None:
    if not _is_working_tree_clean():
        if skip_git_checks:
            warning("Working tree is not clean. Bypassing this check due to the --force flag.")
        else:
            error(
                "Working tree is not clean. Commit, stash, or clean changes before publishing "
                "(use --force to override)."
            )
            raise typer.Exit(1)
    if require_main_branch and not _is_on_main_branch():
        if skip_git_checks:
            warning("Not on the main branch. Bypassing this check due to the --force flag.")
        else:
            error("Publishing is only supported from the main branch. Switch to 'main' or pass --force to override.")
            raise typer.Exit(1)

    info(f"Refreshing tags from {remote}...")
    gitta.run_git("fetch", remote, "--tags", "--force")

    tag_prefix = _tag_prefix_for_package(package)
    next_version = (
        _get_next_version(package=package, version_override=version_override)
        if create_and_push_tag_to_monorepo
        else None
    )
    next_tag = f"{tag_prefix}{next_version}" if next_version else None

    package_name = _package_dir_for_package(package)

    info("--------------------------------")
    info("Release summary:\n")
    print()
    print(f"  Package: {package_name}")
    print(f"  Branch: {gitta.get_current_branch()}")
    print(f"  Commit: {gitta.get_current_commit()}")
    if create_and_push_tag_to_monorepo:
        print()
        if latest_version := _get_latest_version_for_package(package):
            print(f"  Previous tag: {tag_prefix}{latest_version}")
        else:
            print("  Previous tag: (none found)")
        print(f"  Next tag: {next_tag}")
    print()
    info("--------------------------------")
    info("")

    if create_and_push_tag_to_monorepo:
        assert next_version is not None
        assert next_tag is not None

        mettagrid_version_to_publish: str | None = None
        softmax_version_to_publish: str | None = None

        # For cogames, optionally publish mettagrid after first pinning the planned version.
        if package == Package.COGAMES and mettagrid_version_to_pin is None:
            if typer.confirm(
                "Also publish mettagrid first (and update cogames' mettagrid pin)?",
                default=True,
            ):
                mettagrid_version_to_publish = _get_next_version(
                    package=Package.METTAGRID,
                    version_override=None,
                )
                mettagrid_version_to_pin = mettagrid_version_to_publish
                info(f"Will publish mettagrid {mettagrid_version_to_publish} after updating cogames' dependency pins.")
            else:
                compat = get_compat_version()
                mettagrid_latest = _get_latest_version_for_compat(Package.METTAGRID, compat)
                if mettagrid_latest:
                    mettagrid_version_to_pin = mettagrid_latest
                    info(f"Pinning mettagrid to latest compat-{compat} version: {mettagrid_latest}")
                else:
                    info("No mettagrid version found for current compat; skipping mettagrid pin.")

        if package == Package.COGAMES and softmax_version_to_pin is None:
            if typer.confirm(
                "Also publish softmax-cli first (and update cogames' softmax-cli pin)?",
                default=True,
            ):
                softmax_version_to_publish = _get_next_version(
                    package=Package.SOFTMAX,
                    version_override=None,
                )
                softmax_version_to_pin = softmax_version_to_publish
                info(f"Will publish softmax-cli {softmax_version_to_publish} after updating cogames' dependency pins.")
            else:
                softmax_latest = _get_latest_version_for_package(Package.SOFTMAX)
                if softmax_latest:
                    softmax_version_to_pin = softmax_latest
                    info(f"Pinning softmax-cli to latest published version: {softmax_latest}")
                else:
                    info("No softmax-cli version found; skipping softmax-cli pin.")

        pins: dict[str, str] = {}
        if mettagrid_version_to_pin is not None:
            pins["mettagrid"] = mettagrid_version_to_pin
        if softmax_version_to_pin is not None:
            pins["softmax-cli"] = softmax_version_to_pin
        pin_branch_name: str | None = None
        if pins:
            pin_branch_name = _pin_dependency_versions(package=package.value, pins=pins, dry_run=dry_run)

        if mettagrid_version_to_publish is not None:
            print()
            print()
            header("Publishing mettagrid first...")
            mettagrid_version = _publish(
                package=Package.METTAGRID,
                version_override=mettagrid_version_to_publish,
                remote=remote,
                push_git_history_to_child_repo=push_git_history_to_child_repo,
                create_and_push_tag_to_monorepo=create_and_push_tag_to_monorepo,
                mettagrid_version_to_pin=None,
                softmax_version_to_pin=None,
                dry_run=dry_run,
                skip_git_checks=skip_git_checks,
                require_main_branch=False,
            )
            assert mettagrid_version == mettagrid_version_to_publish
            header(f"Published mettagrid with version {mettagrid_version}.")

        if softmax_version_to_publish is not None:
            print()
            print()
            header("Publishing softmax-cli first...")
            softmax_version = _publish(
                package=Package.SOFTMAX,
                version_override=softmax_version_to_publish,
                remote=remote,
                push_git_history_to_child_repo=push_git_history_to_child_repo,
                create_and_push_tag_to_monorepo=create_and_push_tag_to_monorepo,
                mettagrid_version_to_pin=None,
                softmax_version_to_pin=None,
                dry_run=dry_run,
                skip_git_checks=skip_git_checks,
                require_main_branch=False,
            )
            assert softmax_version == softmax_version_to_publish
            header(f"Published softmax-cli with version {softmax_version}.")

        if pin_branch_name is not None:
            _submit_pin_branch_for_auto_merge(branch_name=pin_branch_name, dry_run=dry_run)

        child_history_pushed = False
        if package == Package.COGAMES and push_git_history_to_child_repo:
            tag = _create_tag_in_monorepo(package=package, version=next_version, dry_run=dry_run)
            _push_git_history_to_child_repo(package=package_name, dry_run=dry_run)
            child_history_pushed = True
            _push_tag_to_monorepo(tag=tag, remote=remote, dry_run=dry_run)
        else:
            _create_and_push_tag_to_monorepo(package=package, version=next_version, remote=remote, dry_run=dry_run)

        try:
            _post_to_discord(
                package=package,
                version=next_version,
                tag_name=next_tag,
                commit=gitta.get_current_commit(),
                dry_run=dry_run,
            )
        except Exception as exc:
            warning(f"Failed to post to Discord: {exc}")
    else:
        child_history_pushed = False

    if push_git_history_to_child_repo and not child_history_pushed:
        _push_git_history_to_child_repo(package=package_name, dry_run=dry_run)

    if dry_run:
        success("Dry run complete")

    return next_version


def cmd_publish(
    package: Annotated[Package, typer.Argument(help="Package to publish")],
    version: Annotated[
        Optional[str],
        typer.Option("--version", "-v", help="Explicit version to tag (0.{compat}.{patch})"),
    ] = None,
    tag_only: Annotated[
        bool,
        typer.Option("--tag-only", help="Only create/push tag (skip pushing to child repo)"),
    ] = False,
    repo_only: Annotated[
        bool,
        typer.Option("--repo-only", help="Only push to child repo (skip creating/pushing tag)"),
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Preview actions without executing")] = False,
    force: Annotated[bool, typer.Option("--force", help="Bypass branch and clean checks")] = False,
):
    if repo_only and tag_only:
        error("Cannot use --repo-only and --tag-only together")
        raise typer.Exit(1)

    remote = _get_metta_repo_remote()

    _publish(
        package=package,
        version_override=version,
        remote=remote,
        create_and_push_tag_to_monorepo=not repo_only,
        push_git_history_to_child_repo=not tag_only,
        mettagrid_version_to_pin=None,
        softmax_version_to_pin=None,
        dry_run=dry_run,
        skip_git_checks=force,
    )
