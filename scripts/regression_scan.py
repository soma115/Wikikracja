#!/usr/bin/env python3
"""
Regression scan for Bootstrap and deleted CSS references.

Fails if forbidden patterns are found outside documentation/build artifacts.
Intended to run both in CI and locally without a virtualenv.
"""

import os
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

IGNORED_SCAN_DIRS = {'.git', '.venv', 'venv', 'node_modules', 'static', '__pycache__', '.ruff_cache', '.pytest_cache', '.mypy_cache', 'docs', 'media', '.idea'}

IGNORED_SCAN_FILES = {'package-lock.json', 'tailwind.build.css', 'yarn.lock', 'regression_scan.py'}

FORBIDDEN_PATTERNS = [
    (r'\bdata-bs-[a-zA-Z0-9-]+\b', 'Bootstrap data attribute'),
    (r'\bdjango[_-]bootstrap5\b', 'django-bootstrap5 package'),
    (r'\bcrispy[_-]bootstrap5\b', 'crispy-bootstrap5 package'),
    (r'\bbootstrap_messages\b', 'Bootstrap messages template tag'),
    (r'--bs-[a-zA-Z0-9-]+', 'Bootstrap CSS variable'),
    (r'\bbootstrap(?:\.min)?\.(?:js|css)\b', 'Bootstrap static file'),
    (r'\bbootstrap\.bundle(?:\.min)?\.js\b', 'Bootstrap JS bundle'),
    (r'\bdjango_tables2/bootstrap5\.html\b', 'Bootstrap table template'),
    (r'\bchat/css/chat\.css\b', 'Deleted chat stylesheet'),
    (r'\bchat/static/chat/css/chat\.css\b', 'Deleted chat stylesheet'),
]

# UI unification guardrails
UI_LINT_PATTERNS = [
    (r'<link[^>]*rel=["\']stylesheet["\'][^>]*>', 'Module-specific <link rel="stylesheet">; use the Tailwind pipeline only'),
    (r'\bstyle=(["\'])(.*?)\1', 'Inline style attribute; use a Tailwind utility or CSS variable'),
]

UI_LINT_ALLOWED_STYLESHEETS = {'tailwind.build.css', 'tokens.css', 'all.min.css', 'ui-standards.css'}

UI_LINT_EXCEPTIONS = {
    'docs/UI_STANDARDS.html',  # reference docs may intentionally demonstrate patterns
    'chat/templates/chat/chat.html',  # chat is in active rework
}

UI_LINT_ALLOWED_INLINE_RE = re.compile(r'^\s*--[a-zA-Z-]+\s*:')

EXECUTABLE_SCRIPT_RE = re.compile(r"""<script(?![^>]*[ \t\r\n]src[ \t\r\n]*=)(?![^>]*type[ \t\r\n]*=[ \t\r\n]*["'](?:application/json|application/ld[+]json|importmap)["'])[^>]*>""", re.IGNORECASE | re.DOTALL)

EXECUTABLE_SCRIPT_EXCEPTIONS = {
    'docs/UI_STANDARDS.html'  # reference docs may intentionally demonstrate patterns
}

DELETED_CSS_PATHS = [
    'home/css/base.css',
    'home/css/navigation.css',
    'home/css/forms.css',
    'home/css/buttons.css',
    'home/css/feedback.css',
    'home/css/tables.css',
    'home/css/typography.css',
    'home/css/modules.css',
    'home/css/utilities.css',
    'home/css/layout.css',
    'home/css/light-mode.css',
    'home/css/darkly.css',
    'home/css/cards.css',
    'home/static/home/css/base.css',
    'home/static/home/css/navigation.css',
    'home/static/home/css/forms.css',
    'home/static/home/css/buttons.css',
    'home/static/home/css/feedback.css',
    'home/static/home/css/tables.css',
    'home/static/home/css/typography.css',
    'home/static/home/css/modules.css',
    'home/static/home/css/utilities.css',
    'home/static/home/css/layout.css',
    'home/static/home/css/light-mode.css',
    'home/static/home/css/darkly.css',
    'home/static/home/css/cards.css',
    'chat/static/chat/css/chat.css',
]


def _scan_should_ignore(dirs):
    """Remove ignored directories in-place for os.walk."""
    for d in list(dirs):
        if d in IGNORED_SCAN_DIRS:
            dirs.remove(d)


def run_regression_scan():
    """Search the repository for Bootstrap or deleted-CSS references."""
    issues = []
    compiled = [(re.compile(p, re.IGNORECASE), desc) for p, desc in FORBIDDEN_PATTERNS]

    for root, dirs, files in os.walk(BASE_DIR):
        _scan_should_ignore(dirs)
        for name in files:
            if name in IGNORED_SCAN_FILES:
                continue
            if name.endswith(('.pyc', '.pyo')):
                continue
            path = Path(root) / name
            try:
                text = path.read_text(encoding='utf-8', errors='ignore')
            except Exception:
                continue
            rel = path.relative_to(BASE_DIR)
            for pattern, desc in compiled:
                for i, line in enumerate(text.splitlines(), 1):
                    if pattern.search(line):
                        issues.append(f"{rel}:{i}: {desc}")
                        break
            for deleted in DELETED_CSS_PATHS:
                if deleted in text:
                    for i, line in enumerate(text.splitlines(), 1):
                        if deleted in line:
                            issues.append(f"{rel}:{i}: deleted stylesheet reference: {deleted}")
                            break

    if issues:
        print("\n".join(issues))
        print(f"\n{len(issues)} regression issue(s) found.")
        return 1
    print("Regression scan: OK (no Bootstrap/deleted-CSS references found).")
    return 0


def run_ui_lint():
    """Search templates for UI-unification violations."""
    issues = []
    compiled = [(re.compile(p), desc) for p, desc in UI_LINT_PATTERNS]

    for root, dirs, files in os.walk(BASE_DIR):
        _scan_should_ignore(dirs)
        for name in files:
            if not name.endswith('.html'):
                continue
            if name in IGNORED_SCAN_FILES:
                continue
            path = Path(root) / name
            rel = path.relative_to(BASE_DIR)
            rel_str = '/'.join(rel.parts)
            if any(rel_str.endswith(exc) or str(rel).endswith(exc) for exc in UI_LINT_EXCEPTIONS):
                continue
            try:
                text = path.read_text(encoding='utf-8', errors='ignore')
            except Exception:
                continue
            for pattern, desc in compiled:
                for i, line in enumerate(text.splitlines(), 1):
                    match = pattern.search(line)
                    if not match:
                        continue
                    snippet = match.group(0)
                    # Allow the global stylesheets (Tailwind, tokens, icons, docs).
                    if 'stylesheet' in desc:
                        if any(allowed in snippet for allowed in UI_LINT_ALLOWED_STYLESHEETS):
                            continue
                    # Allow inline styles that only set CSS custom properties.
                    if 'Inline style' in desc:
                        content = match.group(2)
                        if UI_LINT_ALLOWED_INLINE_RE.match(content):
                            continue
                    issues.append(f"{rel}:{i}: {desc}")
                    break

    if issues:
        print("\n".join(issues))
        print(f"\n{len(issues)} UI unification issue(s) found.")
        return 1
    print("UI lint: OK (no inline styles or module stylesheets found).")
    return 0


def run_inline_script_lint():
    """Search templates for executable inline scripts."""
    issues = []

    for root, dirs, files in os.walk(BASE_DIR):
        _scan_should_ignore(dirs)
        for name in files:
            if not name.endswith('.html'):
                continue
            path = Path(root) / name
            rel = path.relative_to(BASE_DIR)
            rel_str = '/'.join(rel.parts)
            if any(rel_str.endswith(exc) or str(rel).endswith(exc) for exc in EXECUTABLE_SCRIPT_EXCEPTIONS):
                continue
            try:
                text = path.read_text(encoding='utf-8', errors='ignore')
            except Exception:
                continue
            for match in EXECUTABLE_SCRIPT_RE.finditer(text):
                line = text[: match.start()].count('\n') + 1
                issues.append(f"{rel}:{line}: executable inline <script>; move behavior to a static JS module or use application/json data")

    if issues:
        print("\n".join(issues))
        print(f"\n{len(issues)} executable inline script issue(s) found.")
        return 1
    print("Inline script lint: OK (no executable inline scripts found).")
    return 0


def main():
    exit_code = run_regression_scan()
    if exit_code:
        sys.exit(exit_code)
    exit_code = run_ui_lint()
    if exit_code:
        sys.exit(exit_code)
    sys.exit(run_inline_script_lint())


if __name__ == "__main__":
    main()
