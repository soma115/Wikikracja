from core import realtime_state_registry
from core.realtime_state_registry import collect_realtime_group_names, collect_realtime_initial_state, register_realtime_group_provider, register_realtime_state_provider


def test_realtime_initial_state_is_collected_by_protocol_key(monkeypatch):
    monkeypatch.setattr(realtime_state_registry, '_providers', {})
    register_realtime_state_provider('transcription_state', lambda: {'active': True})

    assert collect_realtime_initial_state() == {'transcription_state': {'active': True}}


def test_realtime_state_provider_can_be_replaced(monkeypatch):
    monkeypatch.setattr(realtime_state_registry, '_providers', {})
    register_realtime_state_provider('transcription_state', lambda: {'active': False})
    register_realtime_state_provider('transcription_state', lambda: {'active': True})

    assert collect_realtime_initial_state()['transcription_state'] == {'active': True}


def test_realtime_group_providers_are_collected_once_in_registration_order(monkeypatch):
    monkeypatch.setattr(realtime_state_registry, '_group_providers', {})
    register_realtime_group_provider('single', lambda: 'group-a')
    register_realtime_group_provider('multiple', lambda: ['group-a', 'group-b', ''])
    register_realtime_group_provider('empty', lambda: None)

    assert collect_realtime_group_names() == ['group-a', 'group-b']


def test_realtime_group_provider_can_be_replaced(monkeypatch):
    monkeypatch.setattr(realtime_state_registry, '_group_providers', {})
    register_realtime_group_provider('group', lambda: 'old-group')
    register_realtime_group_provider('group', lambda: 'new-group')

    assert collect_realtime_group_names() == ['new-group']


def test_realtime_group_provider_rejects_non_string_group_names(monkeypatch):
    monkeypatch.setattr(realtime_state_registry, '_group_providers', {})
    register_realtime_group_provider('invalid', lambda: ['valid', 7])

    try:
        collect_realtime_group_names()
    except TypeError as exc:
        assert 'must be strings' in str(exc)
    else:
        raise AssertionError('non-string realtime group name was accepted')
