"""Registry for domain-provided realtime socket integrations.

The chat transport must stay independent of domain applications. Domains that
need to include small pieces of current state in the initial websocket payload
or subscribe every realtime connection to a channel group register synchronous
providers in their ``AppConfig.ready()`` hook.
"""

from collections.abc import Iterable
from typing import Callable

RealtimeStateProvider = Callable[[], dict]
RealtimeGroupProvider = Callable[[], str | Iterable[str] | None]

_providers: dict[str, RealtimeStateProvider] = {}
_group_providers: dict[str, RealtimeGroupProvider] = {}


def register_realtime_state_provider(key: str, provider: RealtimeStateProvider) -> None:
    """Register or replace the provider published under ``key``."""
    _providers[key] = provider


def collect_realtime_initial_state() -> dict[str, dict]:
    """Collect the current initial-state fragments keyed by protocol field."""
    return {key: provider() for key, provider in _providers.items()}


def register_realtime_group_provider(key: str, provider: RealtimeGroupProvider) -> None:
    """Register or replace a source of channel groups joined by realtime clients."""
    _group_providers[key] = provider


def collect_realtime_group_names() -> list[str]:
    """Collect deduplicated channel group names without exposing their domain meaning to chat."""
    group_names = []
    for provider in _group_providers.values():
        provided = provider()
        if provided is None:
            continue
        provided_groups = (provided,) if isinstance(provided, str) else tuple(provided)
        for group_name in provided_groups:
            if not isinstance(group_name, str):
                raise TypeError('Realtime group names must be strings')
            if group_name and group_name not in group_names:
                group_names.append(group_name)
    return group_names
