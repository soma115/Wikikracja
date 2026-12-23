"""Meeting participant presence: who listens, who has the microphone on, who has the floor.

The projection is read-only and composed from the citizens-audio session cache
and the floor-control state — the meetings module does not own voice state, it
only translates it into a meeting-workspace shape with display names. Presence
keys are pseudonymized hashes already used by the floor protocol; raw user ids
never leave the server.
"""

from core.utils import user_display_name


def meeting_participants(request_user=None):
    """Return the participant list for the meeting page.

    Each entry: presence_key, display_name, microphone_enabled, is_floor,
    is_self. Participants are ordered for attention: floor owner first, then
    unmuted microphones, then listeners, each group alphabetically.
    """
    from django.contrib.auth import get_user_model

    from obywatele.services import citizens_audio_participants, citizens_audio_room_name, get_citizens_audio_floor_state

    room_name = citizens_audio_room_name()
    if not room_name:
        return []

    sessions = citizens_audio_participants(room_name)
    if not sessions:
        return []

    floor = get_citizens_audio_floor_state(room_name)
    floor_key = floor.get('speaker_key') or ''

    users = get_user_model().objects.filter(pk__in=[session['user_id'] for session in sessions])
    names = {user.pk: user_display_name(user) for user in users}

    self_id = getattr(request_user, 'pk', None)
    participants = []
    for session in sessions:
        display_name = names.get(session['user_id'])
        if not display_name:
            continue
        participants.append(
            {
                'presence_key': session['presence_key'],
                'display_name': display_name,
                'microphone_enabled': bool(session['microphone_enabled']),
                'is_floor': bool(floor_key) and session['presence_key'] == floor_key,
                'is_self': self_id is not None and session['user_id'] == self_id,
            }
        )

    participants.sort(key=lambda p: (not p['is_floor'], not p['microphone_enabled'], p['display_name'].lower()))
    return participants
