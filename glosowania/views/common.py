import logging

from django.http import HttpRequest

from core.signals import vote_state_changed

log = logging.getLogger(__name__)


def _safe_send_vote_state_changed(request: HttpRequest, **kwargs):
    """Wyślij sygnał vote_state_changed, połykając błędy handlerów.

    Awaria powiadomień (e-mail/FCM/WebSocket) nie może przerwać
    zapisu propozycji ani zepsuć redirectu dla użytkownika.
    """
    try:
        vote_state_changed.send(**kwargs)
    except Exception:
        decyzja = kwargs.get('decyzja')
        vote_id = kwargs.get('vote_id')
        decision_id = getattr(decyzja, 'id', vote_id)
        log.exception('vote_state_changed failed in %s for decision %s', kwargs.get('sender'), decision_id)


def _delete_stored_file(storage, name):
    try:
        storage.delete(name)
    except Exception:
        log.exception('Failed to delete parameter proposal file %s', name)
