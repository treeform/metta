from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


def _read_repo_text(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def _assert_pattern(text: str, pattern: str, *, label: str) -> None:
    assert re.search(pattern, text), f"Missing {label}: {pattern}"


@pytest.mark.parametrize(
    ("surface_name", "relative_path"),
    [
        ("dashboard", "dashboard/src/app/layout.tsx"),
        ("bardo", "bardo/src/app/layout.tsx"),
        ("pantheon", "pantheon/src/app/layout.tsx"),
        ("diagnose", "diagnose/src/app/layout.tsx"),
        ("chatprop", "chatprop/src/metta/chatprop/local/frontend/templates/index.html"),
        ("trainboard", "trainboard/src/metta/trainingboard/local/frontend/templates/index.html"),
    ],
)
def test_vibeservatory_surfaces_expose_theme_bootstrap_contract(
    surface_name: str,
    relative_path: str,
) -> None:
    text = _read_repo_text(relative_path)

    _assert_pattern(text, r"params\.get\(['\"]theme['\"]\)", label=f"{surface_name} theme query parsing")
    _assert_pattern(
        text,
        r"setAttribute\(['\"]data-theme['\"],\s*theme\)",
        label=f"{surface_name} explicit theme assignment",
    )
    _assert_pattern(
        text,
        r"removeAttribute\(['\"]data-theme['\"]\)",
        label=f"{surface_name} system theme reset",
    )


@pytest.mark.parametrize(
    ("surface_name", "relative_path"),
    [
        ("dashboard", "dashboard/src/app/layout.tsx"),
        ("bardo", "bardo/src/app/layout.tsx"),
        ("pantheon", "pantheon/src/app/layout.tsx"),
        ("diagnose", "diagnose/src/app/layout.tsx"),
    ],
)
def test_next_vibeservatory_surfaces_suppress_hydration_warning_after_html_theme_bootstrap(
    surface_name: str,
    relative_path: str,
) -> None:
    text = _read_repo_text(relative_path)

    _assert_pattern(
        text,
        r"<html[^>]*suppressHydrationWarning",
        label=f"{surface_name} html hydration suppression",
    )


@pytest.mark.parametrize(
    ("surface_name", "relative_path", "dark_selector", "system_selector"),
    [
        (
            "dashboard",
            "dashboard/src/app/globals.css",
            r":root\[data-theme=['\"]dark['\"]\]",
            r":root:not\(\[data-theme\]\)",
        ),
        (
            "bardo",
            "bardo/src/app/globals.css",
            r"html\[data-theme=['\"]dark['\"]\]",
            r"html:not\(\[data-theme\]\)",
        ),
        (
            "pantheon",
            "pantheon/src/app/globals.css",
            r":root\[data-theme=['\"]dark['\"]\]",
            r":root:not\(\[data-theme\]\)",
        ),
        (
            "diagnose",
            "diagnose/src/app/globals.css",
            r":root\[data-theme=['\"]dark['\"]\]",
            r":root:not\(\[data-theme\]\)",
        ),
        (
            "chatprop",
            "chatprop/src/metta/chatprop/local/frontend/templates/index.html",
            r":root\[data-theme=['\"]dark['\"]\]",
            r":root:not\(\[data-theme\]\)",
        ),
        (
            "trainboard",
            "trainboard/src/metta/trainingboard/local/frontend/templates/index.html",
            r":root\[data-theme=['\"]dark['\"]\]",
            r":root:not\(\[data-theme\]\)",
        ),
    ],
)
def test_vibeservatory_surfaces_define_system_dark_mode_fallback(
    surface_name: str,
    relative_path: str,
    dark_selector: str,
    system_selector: str,
) -> None:
    text = _read_repo_text(relative_path)

    _assert_pattern(text, dark_selector, label=f"{surface_name} dark selector")
    _assert_pattern(text, r"prefers-color-scheme:\s*dark", label=f"{surface_name} system dark media query")
    _assert_pattern(text, system_selector, label=f"{surface_name} system dark selector")


def test_bardo_system_dark_mode_covers_dark_specific_rules() -> None:
    css = _read_repo_text("bardo/src/app/globals.css")

    for selector in (
        r"html:not\(\[data-theme\]\)\s+\.bardo-stats p",
        r"html:not\(\[data-theme\]\)\s+\.bardo-controls",
        r"html:not\(\[data-theme\]\)\s+\.bardo-filter-input",
        r"html:not\(\[data-theme\]\)\s+\.bardo-filter-button-secondary",
        r"html:not\(\[data-theme\]\)\s+\.bardo-commons-label span",
        r"html:not\(\[data-theme\]\)\s+\.bardo-loading span",
        r"html:not\(\[data-theme\]\)\s+\.bardo-footer span",
    ):
        _assert_pattern(css, selector, label="bardo system dark selector coverage")
