#!/usr/bin/env python3
import ast
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from tqdm import tqdm

# === Config ===
ROOT_DIR = "./metta"
OUT_PATH = "./tools/dev/python_imports/misplaced_imports_report.txt"
SKIP_DIRS = {".venv", ".bazel_output"}

# Cache for measured import times
import_timings: dict[str, int] = {}


def measure_import_time(import_stmt: str) -> int:
    cmd = [
        sys.executable,
        "-c",
        (f"import time; start=time.time(); {import_stmt}; print(int((time.time()-start)*1000))"),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return int(result.stdout.strip())
    except Exception:
        return 0


misplaced_imports = defaultdict(list)
embedded_imports = defaultdict(list)


def visit_file(path: str) -> None:
    src = Path(path).read_text(encoding="utf-8")
    try:
        tree = ast.parse(src, filename=path)
    except SyntaxError:
        return

    top_level_import_ids = {id(node) for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))}

    # Track top-level imports, ignoring blank lines and comments
    top_imports_done = False
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if top_imports_done:
                misplaced_imports[path].append((ast.get_source_segment(src, node) or "", node))
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            # Docstring at the top of the file – ignore
            continue
        top_imports_done = True

    # Find embedded imports
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)) and id(node) not in top_level_import_ids:
            embedded_imports[path].append((ast.get_source_segment(src, node) or "", node))


def collect_imports():
    for root, dirs, files in os.walk(ROOT_DIR):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for file in files:
            if file.endswith(".py"):
                visit_file(os.path.join(root, file))


def _write_report_section(out, title: str, items_by_path: dict[str, list[tuple[str, ast.AST]]], *, desc: str) -> None:
    out.write(f"{title}\n\n")
    for path, items in tqdm(items_by_path.items(), desc=desc, unit="file"):
        out.write(f"{path}\n")
        for text, _ in items:
            out.write(f"  [{import_timings.get(text.strip(), 0)}ms] {text}\n")
        out.write("\n")


def write_report():
    with open(OUT_PATH, "w", encoding="utf-8") as out:
        _write_report_section(
            out,
            "=== Imports not at top of file ===",
            misplaced_imports,
            desc="Writing misplaced imports...",
        )
        out.write("\n")
        _write_report_section(
            out,
            "=== Imports inside classes or functions ===",
            embedded_imports,
            desc="Writing embedded imports...",
        )


if __name__ == "__main__":
    collect_imports()

    # Collect unique import statements (full text)
    seen_import_stmts = set()
    for items in list(misplaced_imports.values()) + list(embedded_imports.values()):
        for text, _ in items:
            seen_import_stmts.add(text.strip())

    # Make project root importable
    sys.path.insert(0, os.path.abspath(ROOT_DIR))

    # Measure each unique import statement exactly once
    for stmt in tqdm(sorted(seen_import_stmts), desc="Measuring import times"):
        if stmt not in import_timings:
            import_timings[stmt] = measure_import_time(stmt)

    write_report()
    print(f"Report written to {OUT_PATH}")
