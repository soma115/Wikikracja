#!/usr/bin/env python3
"""Guard the intended direction of imports between Django applications.

The project is a modular monolith. Domain applications may use shared platform
services, and the composition layer (``home``/``zzz``) may know the domains, but
shared modules must not grow upward dependencies on domain code.

Existing violations are pinned in ``ALLOWED_TRANSITIONAL_IMPORTS`` as a ratchet:
they are tolerated while being removed, but the same architecture violation may
not spread to additional files. Remove entries from the allowlist as modules are
cleaned up.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CORE = 'core'
CHAT = 'chat'
MEETINGS = 'meetings'
COMPOSITION_APPS = {'home', 'zzz'}
DOMAIN_APPS = {'ankiety', 'board', 'bookkeeping', 'categories', 'events', 'glosowania', MEETINGS, 'obywatele', 'resources', 'tasks'}
APPLICATIONS = sorted(DOMAIN_APPS | COMPOSITION_APPS | {CORE, CHAT, 'site_settings'})

SKIPPED_DIRECTORIES = {'__pycache__', 'migrations', 'tests'}
SKIPPED_FILENAMES = {'tests.py'}


# Exact ``path -> imported application`` pairs tolerated only during the
# transition. Keep this list sorted and remove entries as the imports are fixed.
ALLOWED_TRANSITIONAL_IMPORTS: frozenset[tuple[str, str]] = frozenset(
    {
        # Broken architectural edges pinned for active cleanup. Do not add entries here.
        ('chat/consumers.py', 'obywatele'),
        ('chat/management/commands/repair_discussion_rooms.py', 'ankiety'),
        ('chat/management/commands/repair_discussion_rooms.py', 'board'),
        ('chat/management/commands/repair_discussion_rooms.py', 'glosowania'),
        ('chat/management/commands/repair_discussion_rooms.py', 'tasks'),
        ('chat/views.py', 'obywatele'),
        ('core/services/notifications.py', 'obywatele'),
        ('core/services/transcription.py', 'board'),
        ('core/services/transcription_analysis.py', 'board'),
        ('glosowania/management/commands/vote.py', 'zzz'),
    }
)


def forbidden_imports_for(app: str) -> set[str]:
    """Return application roots that ``app`` must not import."""
    if app == CORE:
        return DOMAIN_APPS | {CHAT, *COMPOSITION_APPS}
    if app == CHAT:
        return (DOMAIN_APPS - {'categories'}) | {'home'}
    if app in DOMAIN_APPS:
        return set(COMPOSITION_APPS)
    return set()


def is_scanned_file(path: Path) -> bool:
    if any(part in SKIPPED_DIRECTORIES for part in path.parts):
        return False
    if path.name in SKIPPED_FILENAMES or path.name.startswith('test_'):
        return False
    return path.suffix == '.py'


def imported_roots(path: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as error:
        raise RuntimeError(f'Could not parse {path}: {error}') from error

    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split('.')[0])
    return roots


def collect_violations() -> list[str]:
    violations = []
    for app in APPLICATIONS:
        app_dir = BASE_DIR / app
        if not app_dir.is_dir():
            continue
        forbidden = forbidden_imports_for(app)
        if not forbidden:
            continue
        for path in sorted(app_dir.rglob('*.py')):
            if not is_scanned_file(path):
                continue
            relative = path.relative_to(BASE_DIR).as_posix()
            for imported in sorted(imported_roots(path) & forbidden):
                violation = f'{relative} -> {imported}'
                if (relative, imported) not in ALLOWED_TRANSITIONAL_IMPORTS:
                    violations.append(violation)
    return violations


def collect_transitional_usage() -> set[tuple[str, str]]:
    used = set()
    for app in APPLICATIONS:
        app_dir = BASE_DIR / app
        if not app_dir.is_dir():
            continue
        forbidden = forbidden_imports_for(app)
        if not forbidden:
            continue
        for path in sorted(app_dir.rglob('*.py')):
            if not is_scanned_file(path):
                continue
            relative = path.relative_to(BASE_DIR).as_posix()
            for imported in sorted(imported_roots(path) & forbidden):
                if (relative, imported) in ALLOWED_TRANSITIONAL_IMPORTS:
                    used.add((relative, imported))
    return used


def main() -> int:
    violations = collect_violations()
    unused_allowlist_entries = sorted(ALLOWED_TRANSITIONAL_IMPORTS - collect_transitional_usage())

    if violations:
        print('Architecture import violations found:')
        print('\n'.join(f'  {violation}' for violation in violations))
        print('\nShared/platform modules must not import domain applications. Add no new violations; refactor or move the integration instead.')
        return 1

    if unused_allowlist_entries:
        print('Transitional architecture allowlist entries are no longer used and must be removed:')
        print('\n'.join(f'  {path} -> {imported}' for path, imported in unused_allowlist_entries))
        return 1

    print('Architecture import check: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
