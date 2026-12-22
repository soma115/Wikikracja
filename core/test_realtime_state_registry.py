from core import realtime_state_registry
from core.realtime_state_registry import collect_realtime_initial_state, register_realtime_state_provider


def test_realtime_initial_state_is_collected_by_protocol_key(monkeypatch):
    monkeypatch.setattr(realtime_state_registry, '_providers', {})
    register_realtime_state_provider('transcription_state', lambda: {'active': True})

    assert collect_realtime_initial_state() == {'transcription_state': {'active': True}}


def test_realtime_state_provider_can_be_replaced(monkeypatch):
    monkeypatch.setattr(realtime_state_registry, '_providers', {})
    register_realtime_state_provider('transcription_state', lambda: {'active': False})
    register_realtime_state_provider('transcription_state', lambda: {'active': True})

    assert collect_realtime_initial_state()['transcription_state'] == {'active': True}
