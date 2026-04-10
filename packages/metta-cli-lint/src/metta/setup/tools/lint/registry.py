from .runners import make_cpp_runner, make_prettier_runner, make_turbo_js_runner
from .types import FileLinter, ProjectCheck

CHECK_PYRIGHT_PACKAGES = [
    "agent",
    "app_backend",
    "common",
    "metta/gridworks",
    # "metta/rl",
    "packages/cogames",
    "packages/mettagrid/python/src",  # mettagrid/tests is not type-safe yet
]


def get_file_linters() -> list[FileLinter]:
    return [
        FileLinter(
            name="Python",
            format_cmds=(
                ("uv", "run", "--no-sync", "ruff", "check", "--fix", "--force-exclude"),
                ("uv", "run", "--no-sync", "ruff", "format", "--force-exclude"),
            ),
            check_cmds=(
                ("uv", "run", "--no-sync", "ruff", "check", "--force-exclude"),
                ("uv", "run", "--no-sync", "ruff", "format", "--check", "--force-exclude"),
            ),
            extensions=(".py",),
        ),
        FileLinter(
            name="JSON",
            extensions=(".json", ".jsonc", ".code-workspace"),
            required_binaries=("pnpm",),
            runner=make_prettier_runner(
                extensions=(".json", ".jsonc", ".code-workspace"),
                exclude_patterns=(
                    "/charts/",
                    "packages/mettagrid/python/src/mettagrid/renderer/assets/",
                    "packages/mettagrid/nim/mettascope/data/",
                    ".import_linter_cache/",
                    ".grimp_cache/",
                    "app_backend/src/metta/app_backend/generated/",
                ),
            ),
        ),
        FileLinter(
            name="Shell",
            extensions=(".sh", ".bash"),
            required_binaries=("pnpm",),
            runner=make_prettier_runner(
                extensions=(".sh", ".bash"),
            ),
        ),
        FileLinter(
            name="TOML",
            extensions=(".toml",),
            required_binaries=("pnpm",),
            runner=make_prettier_runner(
                extensions=(".toml",),
            ),
        ),
        FileLinter(
            name="YAML",
            extensions=(".yaml", ".yml"),
            required_binaries=("pnpm",),
            runner=make_prettier_runner(
                extensions=(".yaml", ".yml"),
                exclude_patterns=(
                    "/configs/",
                    "/scenes/",
                    "/charts/",
                    ".github/actions/asana/pr_gh_to_asana/test/",
                ),
            ),
        ),
        FileLinter(
            name="Javascript",
            extensions=(".ts", ".tsx", ".js", ".jsx"),
            required_binaries=("pnpm",),
            runner=make_turbo_js_runner(extensions=(".ts", ".tsx", ".js", ".jsx")),
        ),
    ]


def get_project_checks() -> list[ProjectCheck]:
    return [
        ProjectCheck(
            name="Pyright",
            check_cmd=("uv", "run", "--no-sync", "pyright", *CHECK_PYRIGHT_PACKAGES),
            extensions=(".py",),
        ),
        ProjectCheck(
            name="Python Import Linter",
            check_cmd=("env", "GRIMP_PURE_PYTHON=1", "uv", "run", "--no-sync", "lint-imports"),
            extensions=(".py",),
        ),
        ProjectCheck(
            name="C++",
            extensions=(".cpp", ".hpp", ".h", ".c"),
            required_binaries=("clang-format",),
            runner=make_cpp_runner(),
        ),
        ProjectCheck(
            name="TypeScript Type Check",
            check_cmd=("pnpm", "exec", "turbo", "type-check"),
            extensions=(".ts", ".tsx"),
            required_binaries=("pnpm",),
        ),
        ProjectCheck(
            name="CLAUDE.md Symlinks",
            check_cmd=("uv", "run", "--no-sync", "metta", "codebase", "symlink-claude-md", "--check"),
            fix_cmd=("uv", "run", "--no-sync", "metta", "codebase", "symlink-claude-md"),
        ),
    ]
