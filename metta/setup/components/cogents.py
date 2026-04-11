import os
import shutil
from pathlib import Path

from metta.setup.cogents_sync import (
    build_skill_catalog,
    checkout_layout_problems,
    drifted_skill_names,
    merged_skill_dirs,
    skill_catalog_dir,
    skill_source_roots,
    summarize_skill_names,
)
from metta.setup.components.base import SetupModule
from metta.setup.registry import register_module
from metta.setup.utils import info, success, warning

COGENTS_REPO = "git@github.com:Metta-AI/cogents.git"

SKILL_SYMLINKS = (".claude/skills", ".codex/skills", ".cursor/skills")
COGENTS_SYMLINKS: dict[str, str] = {
    ".claude/agents": "subagents",
    ".codex/agents": "subagents",
    ".codex/resources": "prompts",
    ".cursor/agents": "subagents",
    ".agent/prompts": "prompts",
    ".agent/subagents": "subagents",
}


@register_module
class CogentsSetup(SetupModule):
    always_required = True
    install_once = True
    description = "Agent definitions repo (skills, subagents, prompts)"

    def _cogents_dir(self) -> Path:
        env = os.environ.get("COGENTS_PATH")
        if env:
            return Path(env)
        return self.repo_root.parent / "cogents"

    def _skill_catalog_dir(self) -> Path:
        return skill_catalog_dir(self.repo_root)

    def _skill_roots(self, cogents: Path) -> tuple[Path, ...]:
        return skill_source_roots(self.repo_root, cogents)

    def _replace_path(self, path: Path) -> None:
        if path.is_symlink() or path.is_file():
            path.unlink()
            return
        if path.exists():
            shutil.rmtree(path)

    def _link_path(self, link: Path, target: Path) -> None:
        link.parent.mkdir(parents=True, exist_ok=True)
        self._replace_path(link)
        relative_target = Path(os.path.relpath(target, link.parent))
        link.symlink_to(relative_target, target_is_directory=target.is_dir())

    def _sync_existing_checkout(self, cogents: Path, non_interactive: bool) -> None:
        branch = self.run_command(
            ["git", "-C", str(cogents), "branch", "--show-current"],
            capture_output=True,
            non_interactive=non_interactive,
        ).stdout.strip()
        if branch != "main":
            warning(f"Cogents repo is on branch '{branch or 'detached'}'; skipping auto-update.")
            return

        status = self.run_command(
            ["git", "-C", str(cogents), "status", "--short"],
            capture_output=True,
            non_interactive=non_interactive,
        ).stdout.strip()
        if status:
            warning("Cogents repo has local changes; skipping auto-update.")
            return

        fetch = self.run_command(
            ["git", "-C", str(cogents), "fetch", "origin"],
            capture_output=True,
            check=False,
            non_interactive=non_interactive,
        )
        if fetch.returncode != 0:
            warning("Failed to fetch cogents origin; leaving existing checkout as-is.")
            return

        behind = int(
            self.run_command(
                ["git", "-C", str(cogents), "rev-list", "--count", "HEAD..origin/main"],
                capture_output=True,
                non_interactive=non_interactive,
            ).stdout.strip()
            or "0"
        )
        if behind == 0:
            info("Cogents repo already up to date.")
            return

        ahead = int(
            self.run_command(
                ["git", "-C", str(cogents), "rev-list", "--count", "origin/main..HEAD"],
                capture_output=True,
                non_interactive=non_interactive,
            ).stdout.strip()
            or "0"
        )
        if ahead > 0:
            warning("Cogents repo has local commits on main; skipping auto-update.")
            return

        info(f"Fast-forwarding cogents by {behind} commit(s)...")
        self.run_command(
            ["git", "-C", str(cogents), "merge", "--ff-only", "origin/main"],
            capture_output=False,
            non_interactive=non_interactive,
        )

    def _ensure_checkout_layout(self, cogents: Path) -> None:
        problems = checkout_layout_problems(self.repo_root, cogents)
        if problems:
            raise RuntimeError(
                f"Cogents checkout has problems: {'; '.join(problems)}. "
                "Run ./scripts/setup-cogents.sh to repair the sibling cogents clone."
            )

    def check_installed(self) -> bool:
        cogents = self._cogents_dir()
        if not (cogents / ".git").is_dir():
            return False
        if checkout_layout_problems(self.repo_root, cogents):
            return False

        catalog_dir = self._skill_catalog_dir()
        if not catalog_dir.is_dir():
            return False
        expected_catalog = {
            name: path.resolve() for name, path in merged_skill_dirs(self._skill_roots(cogents)).items()
        }
        actual_catalog: dict[str, Path] = {}
        for entry in catalog_dir.iterdir():
            if not entry.is_symlink():
                return False
            actual_catalog[entry.name] = entry.resolve()
        if actual_catalog != expected_catalog:
            return False

        for link_rel in SKILL_SYMLINKS:
            link = self.repo_root / link_rel
            target = self.repo_root / "skills" if link_rel != ".cursor/skills" else catalog_dir
            if not link.is_symlink() or link.resolve() != target.resolve():
                return False

        for link_rel, target_subdir in COGENTS_SYMLINKS.items():
            link = self.repo_root / link_rel
            target = cogents / target_subdir
            if not link.is_symlink() or link.resolve() != target.resolve():
                return False
        return True

    def install(self, non_interactive: bool = False, force: bool = False) -> None:
        cogents = self._cogents_dir()

        if not (cogents / ".git").is_dir():
            info(f"Cloning cogents into {cogents}...")
            info("Using GitHub SSH auth from your local GitHub account (must have Metta-AI access).")
            self.run_command(
                ["git", "clone", COGENTS_REPO, str(cogents)],
                capture_output=False,
                non_interactive=non_interactive,
                check=True,
            )
        else:
            info("Cogents repo already cloned.")
            self._sync_existing_checkout(cogents, non_interactive=non_interactive)

        self._ensure_checkout_layout(cogents)

        skill_roots = self._skill_roots(cogents)
        catalog_dir = self._skill_catalog_dir()
        build_skill_catalog(skill_roots, catalog_dir)
        drifted = drifted_skill_names(skill_roots)
        if drifted:
            warning(
                "Shadowed skill drift detected across metta/cogents; "
                f"earlier roots win in the local catalog. Affected skills: {summarize_skill_names(drifted)}"
            )
        for link_rel in SKILL_SYMLINKS:
            target = self.repo_root / "skills" if link_rel != ".cursor/skills" else catalog_dir
            self._link_path(self.repo_root / link_rel, target)
        for link_rel, target_subdir in COGENTS_SYMLINKS.items():
            self._link_path(self.repo_root / link_rel, cogents / target_subdir)

        success("Cogents linked.")
