"""Registry for domain objects that own discussion rooms.

The chat application defines the generic room/repair mechanics, while domain
applications register their concrete querysets and policy callbacks from their
``AppConfig.ready()`` hooks. This keeps the dependency direction pointed from
domains toward chat instead of making chat import every domain model.
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.db.models import QuerySet

from .permissions import RoomPermissionChecker, register_room_permission_checker

QuerySetFactory = Callable[[], QuerySet]
RepairMemberIds = Callable[[object, set[int]], set[int]]


@dataclass(frozen=True)
class DiscussionSource:
    app_label: str
    queryset_factory: QuerySetFactory
    permission_checker: RoomPermissionChecker | None = None
    repair_member_ids: RepairMemberIds | None = None


_discussion_sources: dict[str, DiscussionSource] = {}


def register_discussion_source(app_label: str, queryset_factory: QuerySetFactory, *, permission_checker: RoomPermissionChecker | None = None, repair_member_ids: RepairMemberIds | None = None) -> None:
    """Register a discussion-room source, rejecting conflicting definitions."""
    if not isinstance(app_label, str) or not app_label.strip():
        raise ValueError('Discussion source app_label must be a non-empty string')
    if not callable(queryset_factory):
        raise TypeError('Discussion source queryset factory must be callable')
    if permission_checker is not None and not callable(permission_checker):
        raise TypeError('Discussion source permission checker must be callable')
    if repair_member_ids is not None and not callable(repair_member_ids):
        raise TypeError('Discussion source repair member rule must be callable')

    source = DiscussionSource(app_label=app_label, queryset_factory=queryset_factory, permission_checker=permission_checker, repair_member_ids=repair_member_ids)
    current = _discussion_sources.get(app_label)
    if current is not None and current != source:
        raise ValueError(f'A discussion source is already registered for {app_label}')

    if permission_checker is not None:
        register_room_permission_checker(app_label, permission_checker)
    _discussion_sources[app_label] = source


def get_discussion_source(app_label: str) -> DiscussionSource | None:
    return _discussion_sources.get(app_label)


def get_discussion_sources() -> dict[str, DiscussionSource]:
    """Return a snapshot in registration order."""
    return dict(_discussion_sources)


def get_discussion_source_queryset(source: DiscussionSource) -> QuerySet:
    """Return a fresh queryset or fail fast when a provider violates the contract."""
    queryset = source.queryset_factory()
    if not isinstance(queryset, QuerySet):
        raise TypeError(f'Discussion source {source.app_label} did not return a queryset')
    return queryset
