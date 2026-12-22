"""Registry for domain-provided initial state sent on the realtime socket.

The chat transport must stay independent of domain applications. Domains that
need to include small pieces of current state in the initial websocket payload
register synchronous providers in their ``AppConfig.ready()`` hook.
"""

from typing import Callable

RealtimeStateProvider = Callable[[], dict]

_providers: dict[str, RealtimeStateProvider] = {}


def register_realtime_state_provider(key: str, provider: RealtimeStateProvider) -> None:
    """Register or replace the provider published under ``key``."""
    _providers[key] = provider


def collect_realtime_initial_state() -> dict[str, dict]:
    """Collect the current initial-state fragments keyed by protocol field."""
    return {key: provider() for key, provider in _providers.items()}
