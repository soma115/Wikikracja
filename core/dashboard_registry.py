"""Registry for per-application dashboard widget providers.

Each application that contributes to the logged-in dashboard, public landing page,
or group settings page:
1. implements one or more context builders in `<app>/dashboard.py`;
2. registers them in `<app>/apps.py::ready()`.

`home` no longer needs to import models from other apps to build the dashboard.
Repeated identical registrations are harmless; reusing a name for a different
provider raises `ValueError`.
"""

from dataclasses import dataclass
from typing import Callable, Optional

DashboardContextProvider = Callable[[object, str], dict]
PublicContextProvider = Callable[[], dict]
GroupSettingsContextProvider = Callable[[object], dict]


@dataclass
class DashboardEntry:
    name: str
    get_context: Optional[DashboardContextProvider] = None
    get_public_context: Optional[PublicContextProvider] = None
    get_group_settings_context: Optional[GroupSettingsContextProvider] = None


_providers: dict[str, DashboardEntry] = {}


def register_dashboard_provider(
    name: str, *, get_context: Optional[DashboardContextProvider] = None, get_public_context: Optional[PublicContextProvider] = None, get_group_settings_context: Optional[GroupSettingsContextProvider] = None
) -> None:
    entry = DashboardEntry(name=name, get_context=get_context, get_public_context=get_public_context, get_group_settings_context=get_group_settings_context)
    existing = _providers.get(name)
    if existing is not None:
        if existing == entry:
            return
        raise ValueError(f"Dashboard provider already registered for {name!r}.")
    _providers[name] = entry


def collect_dashboard_context(user, month_param: str = '') -> dict:
    ctx = {}
    for entry in _providers.values():
        if entry.get_context:
            ctx.update(entry.get_context(user, month_param))
    return ctx


def collect_public_context() -> dict:
    ctx = {}
    for entry in _providers.values():
        if entry.get_public_context:
            ctx.update(entry.get_public_context())
    return ctx


def collect_group_settings_context(user) -> dict:
    ctx = {}
    for entry in _providers.values():
        if entry.get_group_settings_context:
            ctx.update(entry.get_group_settings_context(user))
    return ctx
