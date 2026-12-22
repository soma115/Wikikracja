"""Tests for the email activity digest and new push notification types."""

import secrets
import threading
from datetime import datetime
from datetime import timedelta as td
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from django.utils.html import escape
from django.utils.translation import gettext as _
from django.utils.translation import override

from ankiety.models import Survey
from board.models import Post
from bookkeeping.models import Category, Partner, PaymentDue, PaymentPlan, Transaction
from chat.models import Message, MessageReadBy, Room
from core.models import ReadStatus
from core.services.feed import build_user_digest
from events.models import Event
from glosowania.models import Argument, Decyzja
from home.management.commands.send_email_digest import Command, _collapse_excess_newlines, _period_start
from obywatele.models import CitizenActivity, Country, Uzytkownik
from resources.models import Entity
from tasks.models import Task, TaskVote
from tests.factories import DecyzjaFactory, PostCategoryFactory, PostFactory, UserFactory

FAST_EMAIL_SETTINGS = {'EMAIL_BACKEND': 'django.core.mail.backends.locmem.EmailBackend', 'EMAIL_SEND_DELAY_SECONDS': 0}

FIXED_NOW = timezone.make_aware(datetime(2026, 9, 2, 10, 0, 0))


@pytest.mark.parametrize(('value', 'expected'), [('before\n\n\nafter', 'before\n\nafter'), ('before\r\n\r\n\r\nafter', 'before\n\nafter'), ('before\n\nafter', 'before\n\nafter')])
def test_digest_collapses_excess_newlines(value, expected):
    assert _collapse_excess_newlines(value) == expected


def test_weekly_digest_period_starts_on_saturday():
    saturday = timezone.make_aware(datetime(2026, 9, 5, 9, 0, 0))
    friday = timezone.make_aware(datetime(2026, 9, 4, 9, 0, 0))

    assert _period_start(saturday, 'weekly') == timezone.make_aware(datetime(2026, 9, 5, 8, 0, 0))
    assert _period_start(friday, 'weekly') == timezone.make_aware(datetime(2026, 8, 29, 8, 0, 0))


def _drain_threads():
    main = threading.main_thread()
    for t in threading.enumerate():
        if t is main or not t.daemon:
            continue
        t.join(timeout=5)


@pytest.fixture
def digest_user(db):
    user = UserFactory(username='digestuser', email='digest@example.com')
    user.is_active = True
    user.save()
    Uzytkownik.objects.filter(uid=user).update(email_frequency='daily', last_email_digest_at=timezone.now() - td(days=1))
    return user


@pytest.fixture
def another_user(db):
    return UserFactory(username='another', email='another@example.com')


@pytest.mark.django_db
def test_build_user_digest_includes_and_groups_new_voting_arguments(digest_user, another_user):
    decision = DecyzjaFactory(author=another_user, title='Digest argument proposal')
    since = timezone.now() - td(hours=1)
    Decyzja.objects.filter(pk=decision.pk).update(data_ostatniej_modyfikacji=since - td(hours=1))
    Argument.objects.create(decyzja=decision, author=another_user, argument_type='FOR', content='Support the proposal')
    Argument.objects.create(decyzja=decision, author=digest_user, argument_type='AGAINST', content='Oppose the proposal')

    items = build_user_digest(digest_user, since)

    decision_items = [item for item in items if item['content_type'] == 'decision' and item['object_id'] == decision.pk]
    assert len(decision_items) == 1
    assert decision_items[0]['update_count'] == 2
    assert 'proposal' in decision_items[0]['description'].lower()


@pytest.mark.django_db
def test_digest_decision_shows_status_and_new_discussion_argument_hint(digest_user, another_user):
    since = timezone.now() - td(days=1)
    decision = DecyzjaFactory(author=another_user, title='Discussion status proposal', status=Decyzja.Status.DISCUSSION, data_zebrania_podpisow=timezone.localdate())

    item = next(item for item in build_user_digest(digest_user, since) if item['content_type'] == 'decision' and item['object_id'] == decision.pk)

    assert item['discussion_started_on'] == timezone.localdate()
    with override('en'):
        context = Command()._build_digest_context(digest_user, [item])
        text = render_to_string('emails/digest.txt', context)
        html = render_to_string('emails/digest.html', context)

    description = context['sections'][0]['items'][0]['description']
    assert description.startswith('Status: Discussion\nYou can now add arguments for and against it.')
    assert 'Status: Discussion' in text
    assert 'You can now add arguments for and against it.' in text
    assert 'You can now add arguments for and against it.' in html


@pytest.mark.django_db
def test_digest_decision_omits_argument_hint_when_discussion_started_before_digest_window(digest_user, another_user):
    since = timezone.now() - td(days=1)
    decision = DecyzjaFactory(author=another_user, title='Earlier discussion proposal', status=Decyzja.Status.DISCUSSION, data_zebrania_podpisow=timezone.localdate() - td(days=2))

    item = next(item for item in build_user_digest(digest_user, since) if item['content_type'] == 'decision' and item['object_id'] == decision.pk)

    with override('en'):
        context = Command()._build_digest_context(digest_user, [item])

    description = context['sections'][0]['items'][0]['description']
    assert description.startswith('Status: Discussion')
    assert 'You can now add arguments for and against it.' not in description


@pytest.mark.django_db
def test_digest_decision_omits_argument_hint_after_discussion_stage(digest_user, another_user):
    since = timezone.now() - td(days=1)
    decision = DecyzjaFactory(author=another_user, title='Referendum status proposal', status=Decyzja.Status.REFERENDUM, data_zebrania_podpisow=timezone.localdate())

    item = next(item for item in build_user_digest(digest_user, since) if item['content_type'] == 'decision' and item['object_id'] == decision.pk)

    with override('en'):
        context = Command()._build_digest_context(digest_user, [item])

    description = context['sections'][0]['items'][0]['description']
    assert description.startswith('Status: Referendum')
    assert 'You can now add arguments for and against it.' not in description


@pytest.mark.django_db
def test_build_user_digest_includes_recent_votes_on_actions(digest_user, another_user):
    task = Task.objects.create(title='Digest task vote', description='Task description', created_by=another_user, assigned_to=another_user)
    since = timezone.now() - td(hours=1)
    Task.objects.filter(pk=task.pk).update(updated_at=since - td(hours=1))
    TaskVote.objects.create(task=task, user=digest_user, value=TaskVote.Value.UP)

    items = build_user_digest(digest_user, since)

    task_items = [item for item in items if item['content_type'] == 'task' and item['object_id'] == task.pk]
    assert len(task_items) == 1
    assert task_items[0]['update_count'] == 1
    assert task_items[0]['activity_kind'] == 'vote'


@pytest.mark.django_db
def test_build_user_digest_includes_recent_calendar_change_beyond_upcoming_horizon(digest_user):
    since = timezone.now() - td(hours=1)
    event = Event.objects.create(title='Changed calendar event', description='Changed details', start_date=timezone.now() + td(days=20), frequency='once')

    items = build_user_digest(digest_user, since)

    event_items = [item for item in items if item['content_type'] == 'event' and item['object_id'] == event.pk]
    assert len(event_items) == 1
    assert event_items[0]['activity_kind'] == 'change'
    assert event_items[0]['description'] == 'Changed details'


@pytest.mark.django_db
def test_build_user_digest_includes_modified_survey(digest_user, another_user):
    since = timezone.now() - td(hours=1)
    survey = Survey.objects.create(title='Survey before edit', description='Initial', end_date=timezone.now() + td(days=30), author=another_user)
    Survey.objects.filter(pk=survey.pk).update(created_at=since - td(hours=1), updated_at=since - td(hours=1))
    survey.refresh_from_db()
    survey.title = 'Survey after edit'
    survey.description = 'Updated survey details'
    survey.save()

    items = build_user_digest(digest_user, since)

    survey_item = next(item for item in items if item['content_type'] == 'survey' and item['object_id'] == survey.pk)
    assert survey_item['title'] == 'Survey after edit'
    assert survey_item['description'] == 'Updated survey details'


@pytest.mark.django_db
def test_build_user_digest_includes_modified_transaction(digest_user, another_user):
    asset = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, code='DIG', name='Digest currency', symbol='DIG')
    partner = Partner.objects.create(name='Digest finance partner')
    transaction = Transaction.objects.create(entity=asset, partner=partner, amount=25, author=another_user)
    since = timezone.now() - td(hours=1)
    Transaction.objects.filter(pk=transaction.pk).update(created_date=since.date() - td(days=1), updated_at=None)
    transaction.refresh_from_db()
    transaction.note = 'Updated transaction details'
    transaction.save()

    items = build_user_digest(digest_user, since)

    transaction_item = next(item for item in items if item['content_type'] == 'transaction' and item['object_id'] == transaction.pk)
    assert transaction_item['description'] == 'Updated transaction details'


@pytest.mark.django_db
def test_build_user_digest_includes_chat_messages(digest_user, another_user):
    room = Room.objects.create(title='Test room', public=True)
    Message.objects.create(room=room, sender=another_user, text='Hello')

    since = timezone.now() - td(hours=1)
    items = build_user_digest(digest_user, since)

    chat_items = [i for i in items if i['content_type'] == 'room_messages']
    assert len(chat_items) == 1
    assert chat_items[0]['message_count'] == 1


@pytest.mark.django_db
def test_digest_html_links_entire_chat_item_to_the_specific_message(digest_user, another_user):
    room = Room.objects.create(title='Clickable message room', public=True)
    message = Message.objects.create(room=room, sender=another_user, text='Open this exact message')
    item = next(item for item in build_user_digest(digest_user, timezone.now() - td(hours=1)) if item['content_type'] == 'room_messages' and item['object_id'] == message.pk)
    context = Command()._build_digest_context(digest_user, [item])

    html = render_to_string('emails/digest.html', context)
    text = render_to_string('emails/digest.txt', context)
    email_item_url = context['sections'][0]['items'][0]['url']

    assert f'<a class="email-item-link" href="{escape(email_item_url)}"><div class="email-item">' in html
    assert f'room_id={room.pk}&amp;message_id={message.pk}' in html
    assert '<span class="email-item-title">Clickable message room — AN</span>' in html
    description_start = html.index('<p class="email-item-desc">Open this exact message</p>')
    assert html.rfind('<a class="email-item-link"', 0, description_start) > html.rfind('</a>', 0, description_start)
    assert html.index('</a>', description_start) > description_start
    assert email_item_url in text


@pytest.mark.django_db
def test_build_user_digest_chat_aggregates_multiple_messages(digest_user, another_user):
    room = Room.objects.create(title='Test room', public=True)
    Message.objects.create(room=room, sender=another_user, text='Hello')
    Message.objects.create(room=room, sender=another_user, text='World')

    since = timezone.now() - td(hours=1)
    items = build_user_digest(digest_user, since)

    chat_items = [i for i in items if i['content_type'] == 'room_messages']
    assert len(chat_items) == 1
    assert chat_items[0]['message_count'] == 2


@pytest.mark.django_db
def test_build_user_digest_filters_private_rooms(digest_user, another_user):
    public_room = Room.objects.create(title='Public', public=True)
    Message.objects.create(room=public_room, sender=another_user, text='Hello public')

    private_room = Room.objects.create(title='Private', public=False)
    private_room.allowed.add(another_user)
    Message.objects.create(room=private_room, sender=another_user, text='Secret')

    since = timezone.now() - td(hours=1)
    items = build_user_digest(digest_user, since)

    chat_items = [i for i in items if i['content_type'] == 'room_messages']
    assert len(chat_items) == 1
    assert 'Public' in chat_items[0]['title']


@pytest.mark.django_db
def test_build_user_digest_excludes_own_messages(digest_user, another_user):
    room = Room.objects.create(title='Test room', public=True)
    Message.objects.create(room=room, sender=digest_user, text='My own')
    Message.objects.create(room=room, sender=another_user, text='From them')

    since = timezone.now() - td(hours=1)
    items = build_user_digest(digest_user, since)

    chat_items = [i for i in items if i['content_type'] == 'room_messages']
    assert len(chat_items) == 1
    assert chat_items[0]['message_count'] == 1


@pytest.mark.django_db
def test_build_user_digest_excludes_items_before_since(digest_user):
    category = PostCategoryFactory()
    post = PostFactory(author=digest_user, category=category, title='Old post', text='<p>body</p>')
    old = timezone.now() - td(hours=2)
    Post.objects.filter(pk=post.pk).update(updated=old)

    since = timezone.now() - td(hours=1)
    items = build_user_digest(digest_user, since)

    old_post_items = [i for i in items if i['content_type'] == 'post' and i['object_id'] == post.pk]
    assert not old_post_items


@pytest.mark.django_db
def test_digest_private_room_title_is_personalized_for_each_member(digest_user, another_user):
    outsider = UserFactory(username='digest_outsider')
    room = Room.objects.create(title='Private digest', public=False)
    room.allowed.add(digest_user, another_user)
    Message.objects.create(room=room, sender=digest_user, text='From first member')
    latest_message = Message.objects.create(room=room, sender=another_user, text='From second member')
    since = timezone.now() - td(hours=1)

    for user, other in ((digest_user, another_user), (another_user, digest_user), (outsider, None)):
        items = [item for item in build_user_digest(user, since) if item['content_type'] == 'room_messages' and item['room_id'] == room.pk]
        if other is None:
            assert items == []
        else:
            assert len(items) == 1
            assert items[0]['title'] == other.username
            assert items[0]['message_count'] == 1
            assert items[0]['url'] == f'/chat/#room_id={room.pk}&message_id={latest_message.pk}'


@pytest.mark.django_db
def test_digest_ignores_read_state_and_includes_messages_at_since_boundary(digest_user, another_user):
    since = timezone.now() - td(hours=1)
    room = Room.objects.create(title='Read digest room', public=True)
    messages = [Message.objects.create(room=room, sender=another_user, text=text) for text in ('Old', 'Boundary', 'Newest')]
    for message, offset in zip(messages, (-1, 0, 1), strict=True):
        Message.objects.filter(pk=message.pk).update(time=since + td(seconds=offset))
        MessageReadBy.objects.create(message=message, user=digest_user)
    room.seen_by.add(digest_user)
    post = PostFactory(author=another_user)
    ReadStatus.objects.create(user=digest_user, content_type=ReadStatus.ContentType.POST, object_id=post.pk)

    items = build_user_digest(digest_user, since)
    chat_items = [item for item in items if item['content_type'] == 'room_messages' and item['room_id'] == room.pk]
    assert len(chat_items) == 1
    assert chat_items[0]['object_id'] == messages[-1].pk
    assert chat_items[0]['description'] == 'Newest'
    assert chat_items[0]['message_count'] == 2
    assert chat_items[0]['update_count'] == 2
    assert any(item['content_type'] == 'post' and item['object_id'] == post.pk for item in items)


@pytest.mark.django_db
def test_digest_omits_rooms_with_only_own_messages(digest_user):
    room = Room.objects.create(title='Only own messages', public=True)
    Message.objects.create(room=room, sender=digest_user, text='My message')

    items = build_user_digest(digest_user, timezone.now() - td(hours=1))

    assert not any(item['content_type'] == 'room_messages' and item['room_id'] == room.pk for item in items)


@pytest.mark.django_db
@pytest.mark.parametrize('room_flags', [{'archived': True}, {'is_inbox': True}])
def test_digest_omits_archived_rooms_and_guest_inbox(digest_user, another_user, room_flags):
    room = Room.objects.create(title='Excluded room', public=True)
    Message.objects.create(room=room, sender=another_user, text='Excluded message')
    Room.objects.filter(pk=room.pk).update(**room_flags)

    items = build_user_digest(digest_user, timezone.now() - td(hours=1))

    assert not any(item['content_type'] == 'room_messages' and item['room_id'] == room.pk for item in items)


@pytest.mark.django_db
def test_digest_omits_system_inbox_room(digest_user, another_user):
    room = Room.objects.get(system_key='inbox')
    Message.objects.create(room=room, sender=another_user, text='Excluded system Inbox message')

    items = build_user_digest(digest_user, timezone.now() - td(hours=1))

    assert not any(item['content_type'] == 'room_messages' and item['room_id'] == room.pk for item in items)


@pytest.mark.django_db
def test_digest_groups_citizen_activities_by_user_and_keeps_latest(digest_user, another_user):
    since = timezone.now() - td(hours=1)
    CitizenActivity.objects.filter(uzytkownik__uid__in=(digest_user, another_user)).update(timestamp=since - td(seconds=1))
    activities = [
        CitizenActivity.objects.create(uzytkownik=user.uzytkownik, activity_type=activity_type)
        for user, activity_type in (
            (another_user, CitizenActivity.ActivityType.NEW_CANDIDATE),
            (another_user, CitizenActivity.ActivityType.USER_ACTIVATED),
            (digest_user, CitizenActivity.ActivityType.USER_ACTIVATED),
        )
    ]
    for index, activity in enumerate(activities):
        CitizenActivity.objects.filter(pk=activity.pk).update(timestamp=since + td(minutes=index + 1))

    items = [item for item in build_user_digest(digest_user, since) if item['content_type'] == 'citizen']

    assert [(item['author'].pk, item['object_id'], item['update_count']) for item in items] == [(digest_user.pk, activities[2].pk, 1), (another_user.pk, activities[1].pk, 2)]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ('now_local', 'next_day_event_local'), [(datetime(2026, 3, 28, 8, 30), datetime(2026, 3, 29, 23, 30)), (datetime(2026, 10, 24, 8, 30), datetime(2026, 10, 25, 23, 30))], ids=('spring-forward', 'fall-back')
)
def test_digest_includes_all_of_next_local_day_and_excludes_the_following_day(digest_user, now_local, next_day_event_local):
    with timezone.override('Europe/Warsaw'):
        now = timezone.make_aware(now_local)
        next_day_event = timezone.make_aware(next_day_event_local)
        following_day_start = timezone.make_aware(datetime.combine(next_day_event_local.date() + td(days=1), datetime.min.time()))
        within = Event.objects.create(title='Within', start_date=next_day_event, frequency='once', is_active=True)
        too_late = Event.objects.create(title='Too late', start_date=following_day_start, frequency='once', is_active=True)

        with patch('core.services.feed.timezone.now', return_value=now):
            items = [item for item in build_user_digest(digest_user, now - td(hours=1)) if item['content_type'] == 'event']
    within_items = [item for item in items if item['object_id'] == within.pk]
    too_late_items = [item for item in items if item['object_id'] == too_late.pk]

    assert len(within_items) == 1
    assert within_items[0]['activity_kind'] == 'upcoming'
    assert len(too_late_items) == 1
    assert too_late_items[0]['activity_kind'] == 'change'


@pytest.mark.django_db
def test_digest_sorts_newest_posts_first_then_upcoming_events(digest_user):
    now = timezone.now()
    later = Event.objects.create(title='Later', start_date=now + td(hours=12), frequency='once', is_active=True)
    earlier = Event.objects.create(title='Earlier', start_date=now + td(hours=6), frequency='once', is_active=True)
    older = PostFactory(author=digest_user)
    newer = PostFactory(author=digest_user)
    Post.objects.filter(pk=older.pk).update(updated=now - td(minutes=2))
    Post.objects.filter(pk=newer.pk).update(updated=now - td(minutes=1))
    expected = [('post', newer.pk), ('post', older.pk), ('event', earlier.pk), ('event', later.pk)]

    items = build_user_digest(digest_user, now - td(hours=1))

    assert [(item['content_type'], item['object_id']) for item in items if (item['content_type'], item['object_id']) in expected] == expected


@pytest.mark.django_db
def test_digest_sorts_transactions_by_newest_first_when_timestamps_match(digest_user):
    now = timezone.now()
    asset = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, code='DIG', name='Digest currency', symbol='DIG')
    partner = Partner.objects.create(name='Digest finance partner')
    older = Transaction.objects.create(entity=asset, partner=partner, amount=10)
    newer = Transaction.objects.create(entity=asset, partner=partner, amount=20)
    Transaction.objects.filter(pk__in=(older.pk, newer.pk)).update(created_date=timezone.localdate(), updated_at=None)

    items = build_user_digest(digest_user, now - td(days=1))
    transaction_ids = [item['object_id'] for item in items if item['content_type'] == 'transaction']

    assert transaction_ids == [newer.pk, older.pk]


@pytest.mark.django_db
@pytest.mark.parametrize('latest_anonymous', [False, True])
def test_digest_author_follows_latest_message_anonymity(digest_user, another_user, latest_anonymous):
    room = Room.objects.create(title='Digest privacy', public=True)
    since = timezone.now() - td(hours=1)
    previous = Message.objects.create(room=room, sender=another_user, anonymous=not latest_anonymous, text='Earlier message')
    latest = Message.objects.create(room=room, sender=another_user, anonymous=latest_anonymous, text='Latest message')
    Message.objects.filter(pk=previous.pk).update(time=since + td(minutes=1))
    Message.objects.filter(pk=latest.pk).update(time=since + td(minutes=2))

    item = next(item for item in build_user_digest(digest_user, since) if item['content_type'] == 'room_messages' and item['room_id'] == room.pk)
    assert item['object_id'] == latest.pk
    assert item['description'] == latest.text
    assert item['author'] == (None if latest_anonymous else another_user)
    assert item['message_count'] == item['update_count'] == 2
    context = Command()._build_digest_context(digest_user, [item])
    title = context['sections'][0]['items'][0]['title']
    assert ('AN' in title) is (not latest_anonymous)
    assert room.title in title


@pytest.mark.django_db
def test_digest_mentions_are_prominent_in_html_and_text(digest_user, another_user):
    room = Room.objects.create(title='Mentioned room', public=True)
    Message.objects.create(room=room, sender=another_user, text=f'Hej @{digest_user.username.upper()}')
    item = next(item for item in build_user_digest(digest_user, timezone.now() - td(hours=1)) if item['content_type'] == 'room_messages' and item['room_id'] == room.pk)
    assert item['is_mentioned']

    context = Command()._build_digest_context(digest_user, [item])
    label = f'[{_("mentioned you")}]'
    assert context['sections'][0]['items'][0]['title'].startswith(f'{label} ')
    assert label in render_to_string('emails/digest.html', context)
    assert label in render_to_string('emails/digest.txt', context)


@pytest.mark.django_db
def test_digest_context_uses_initials_for_authors_but_not_intro(digest_user, another_user):
    digest_user.first_name = 'Anna'
    digest_user.last_name = 'Nowak'
    digest_user.save(update_fields=['first_name', 'last_name'])
    another_user.first_name = 'Jan'
    another_user.last_name = 'Kowalski'
    another_user.save(update_fields=['first_name', 'last_name'])
    room = Room.objects.create(title='Initials room', public=True)
    message = Message.objects.create(room=room, sender=another_user, text='Hello')
    item = next(item for item in build_user_digest(digest_user, timezone.now() - td(hours=1)) if item['object_id'] == message.pk)

    context = Command()._build_digest_context(digest_user, [item])
    title = context['sections'][0]['items'][0]['title']

    assert title == 'Initials room — JK'
    assert 'Jan Kowalski' not in title
    assert 'Anna Nowak' not in context['digest_intro']
    assert 'AN' not in context['digest_intro']


@pytest.mark.django_db
def test_digest_context_attaches_team_requests_to_the_matching_task(digest_user):
    timestamp = timezone.now()
    item = {'content_type': 'task', 'object_id': 42, 'title': 'Join task', 'url': '/tasks/42/', 'timestamp': timestamp, 'description': '', 'update_count': 1}
    request = {'task_id': 42, 'task_title': 'Join task', 'helper_name': 'JK', 'timestamp': timestamp, 'url': '/tasks/42/'}

    context = Command()._build_digest_context(digest_user, [item], team_requests=[request])

    task_items = [item for section in context['sections'] for item in section['items']]
    assert len(task_items) == 1
    assert task_items[0]['team_requests'] == ['JK']
    assert 'JK</p>' in context['sections_html']


@override_settings(**FAST_EMAIL_SETTINGS)
class SendEmailDigestCommandTest(TransactionTestCase):
    def setUp(self):
        Country.objects.get_or_create(code='PL', defaults={'name': 'Poland'})

    def _make_active_user(self, username, email):
        password = secrets.token_urlsafe(16)
        user = User.objects.create_user(username=username, email=email, password=password)
        user.is_active = True
        user.save()
        Uzytkownik.objects.filter(uid=user).update(email_frequency='daily', last_email_digest_at=FIXED_NOW - td(days=1))
        return user

    def _create_digest_post(self, author):
        """Create a fresh post that is guaranteed to appear in the digest."""
        from board.models import Post, PostCategory

        category = PostCategory.objects.create(name='Digest', priority=1)
        return Post.objects.create(title='Digest post', text='<p>body</p>', author=author, category=category, visibility=Post.Visibility.PUBLIC)

    def _run_digest(self):
        with patch('home.management.commands.send_email_digest.timezone.now', return_value=FIXED_NOW):
            call_command('send_email_digest')
        _drain_threads()

    def test_queue_flag_enqueues_digest_without_advancing_sent_marker(self):
        user = self._make_active_user('queued-digest', 'queued-digest@example.com')
        user.uzytkownik.refresh_from_db()
        original_marker = user.uzytkownik.last_email_digest_at
        self._create_digest_post(user)

        with override_settings(DIGEST_EMAIL_QUEUE_ENABLED=True), patch('home.management.commands.send_email_digest.enqueue_email_digest') as enqueue:
            self._run_digest()

        enqueue.assert_called_once()
        assert enqueue.call_args.kwargs['user_id'] == user.pk
        assert enqueue.call_args.kwargs['period_key']
        assert not mail.outbox
        user.uzytkownik.refresh_from_db()
        assert user.uzytkownik.last_email_digest_at == original_marker

    def test_queue_failure_does_not_advance_sent_marker(self):
        user = self._make_active_user('failed-queue-digest', 'failed-queue-digest@example.com')
        user.uzytkownik.refresh_from_db()
        original_marker = user.uzytkownik.last_email_digest_at
        self._create_digest_post(user)

        with override_settings(DIGEST_EMAIL_QUEUE_ENABLED=True), patch('home.management.commands.send_email_digest.enqueue_email_digest', side_effect=RuntimeError('Redis unavailable')):
            self._run_digest()

        user.uzytkownik.refresh_from_db()
        assert user.uzytkownik.last_email_digest_at == original_marker
        assert not mail.outbox

    def test_unpaid_member_payment_is_first_digest_section_until_posted(self):
        user = self._make_active_user('member-due', 'member-due@example.com')
        asset = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, code='DUE', name='Due asset', symbol='D')
        category = Category.objects.create(name='Due category')
        plan = PaymentPlan.objects.create(
            name='Annual membership',
            direction=PaymentPlan.Direction.INCOMING,
            amount=100,
            entity=asset,
            category=category,
            recurrence=PaymentPlan.Recurrence.YEARLY,
            first_due_date=timezone.localdate(FIXED_NOW),
            author=user,
        )
        due = PaymentDue.objects.create(plan=plan, name=plan.name, direction=plan.direction, amount=plan.amount, entity=asset, category=category, due_date=timezone.localdate(FIXED_NOW), debtor=user)
        transaction = Transaction.objects.create(
            type=Transaction.INCOMING, status=Transaction.Status.PLANNED, entity=asset, category=category, amount=due.amount, payment_received_date=due.due_date, note=due.name, author=user, payment_due=due
        )
        decision = Decyzja.objects.create(title='Restarted after reminder', referendum_restart_count=1, status=Decyzja.Status.REFERENDUM, data_referendum_stop=timezone.localdate(FIXED_NOW))
        Decyzja.objects.filter(pk=decision.pk).update(data_ostatniej_modyfikacji=FIXED_NOW - td(hours=1))

        with patch('home.management.commands.send_email_digest.build_user_digest', return_value=[]):
            self._run_digest()

        email = next(item for item in mail.outbox if user.email in item.to)
        html = email.alternatives[0][0]
        with override('pl'):
            payment_title = str(_('Important: unpaid membership payments'))
            restart_title = str(_('Important: voting was restarted after a technical failure'))
        assert payment_title in email.body
        assert email.body.index(payment_title) < email.body.index(restart_title)
        assert email.body.index(payment_title) < email.body.index('Annual membership')
        payment_link_start = html.index('<a class="email-critical-item email-critical-link"')
        payment_link_end = html.index('</a>', payment_link_start)
        assert 'Annual membership' in html[payment_link_start:payment_link_end]
        assert Command._get_unpaid_payment_dues(user, timezone.localdate(FIXED_NOW))
        transaction.status = Transaction.Status.POSTED
        transaction.save(update_fields=['status'])
        assert Command._get_unpaid_payment_dues(user, timezone.localdate(FIXED_NOW)) == []

    def test_unassigned_payment_is_in_treasurers_digest(self):
        user = self._make_active_user('treasurer-due', 'treasurer-due@example.com')
        asset = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, code='TREAS', name='Treasurer asset', symbol='T')
        category = Category.objects.create(name='Treasurer category')
        plan = PaymentPlan.objects.create(
            name='Shared expense',
            direction=PaymentPlan.Direction.OUTGOING,
            amount=75,
            entity=asset,
            category=category,
            recurrence=PaymentPlan.Recurrence.ONCE,
            first_due_date=timezone.localdate(FIXED_NOW),
            author=user,
            treasurer=user,
            is_active=False,
        )
        due = PaymentDue.objects.create(plan=plan, name=plan.name, direction=plan.direction, amount=plan.amount, entity=asset, category=category, due_date=timezone.localdate(FIXED_NOW), treasurer=user)

        with patch('home.management.commands.send_email_digest.build_user_digest', return_value=[]):
            self._run_digest()

        email = next(item for item in mail.outbox if user.email in item.to)
        assert 'Shared expense' in email.body
        assert 'Shared expense' in email.alternatives[0][0]
        assert Command._get_unpaid_payment_dues(user, timezone.localdate(FIXED_NOW)) == [due]

    def test_digest_sends_email_to_due_user(self):
        user = self._make_active_user('citizen', 'citizen@example.com')
        self._create_digest_post(user)

        self._run_digest()

        emails = [e for e in mail.outbox if user.email in e.to]
        assert len(emails) == 1
        html = emails[0].alternatives[0][0]
        assert 'class="email-intro-panel"' in html
        assert 'class="email-header-panel"' in html
        assert '<p class="email-kicker">' in html
        assert '<a class="email-button" href="' in html
        assert str(_('Manage email notifications')) in html
        assert '/obywatele/settings/' in html

    def test_digest_puts_restarted_votes_first_with_links(self):
        user = self._make_active_user('restart-recipient', 'restart@example.com')
        decision = Decyzja.objects.create(title='Restarted referendum', referendum_restart_count=1, status=Decyzja.Status.REFERENDUM, data_referendum_stop=timezone.localdate(FIXED_NOW))
        Decyzja.objects.filter(pk=decision.pk).update(data_ostatniej_modyfikacji=FIXED_NOW - td(hours=1))

        self._run_digest()

        email = next(e for e in mail.outbox if user.email in e.to)
        html = email.alternatives[0][0]
        assert str(_('Important: voting was restarted after a technical failure')) in email.body
        assert 'Restarted referendum' in email.body
        assert f'/glosowania/details/{decision.pk}/' in email.body
        assert email.body.index(str(_('Important: voting was restarted after a technical failure'))) < email.body.index('Restarted referendum')
        restart_link_start = html.index('<a class="email-critical-item email-critical-link"')
        restart_link_end = html.index('</a>', restart_link_start)
        assert 'Restarted referendum' in html[restart_link_start:restart_link_end]

    def test_citizen_candidate_full_name_is_replaced_with_initials(self):
        recipient = self._make_active_user('citizen-digest-recipient', 'citizen-digest@example.com')
        candidate = self._make_active_user('candidate-user', 'candidate@example.com')
        candidate.first_name = 'Anna'
        candidate.last_name = 'Nowak'
        candidate.save(update_fields=['first_name', 'last_name'])
        Uzytkownik.objects.filter(uid=candidate).update(email_frequency='never')
        activity = CitizenActivity.objects.create(uzytkownik=candidate.uzytkownik, activity_type=CitizenActivity.ActivityType.NEW_CANDIDATE, description='jest kandydatem na obywatela')
        CitizenActivity.objects.filter(pk=activity.pk).update(timestamp=FIXED_NOW - td(hours=1))

        self._run_digest()

        email = next(item for item in mail.outbox if recipient.email in item.to)
        assert 'Anna Nowak' not in email.body
        assert 'AN -' in email.body
        assert 'Anna Nowak' not in email.alternatives[0][0]
        assert 'AN -' in email.alternatives[0][0]

    def test_digest_includes_only_restarts_since_previous_digest(self):
        user = self._make_active_user('restart-window', 'restart-window@example.com')
        stop_date = timezone.localdate(FIXED_NOW) + td(days=1)
        old_restart = Decyzja.objects.create(title='Old restarted referendum', referendum_restart_count=1, status=Decyzja.Status.REFERENDUM, data_referendum_stop=stop_date)
        recent_restart = Decyzja.objects.create(title='Recent restarted referendum', referendum_restart_count=1, status=Decyzja.Status.REFERENDUM, data_referendum_stop=stop_date)
        since = FIXED_NOW - td(days=1)
        Decyzja.objects.filter(pk=old_restart.pk).update(data_ostatniej_modyfikacji=since - td(seconds=1))
        Decyzja.objects.filter(pk=recent_restart.pk).update(data_ostatniej_modyfikacji=since + td(seconds=1))

        self._run_digest()

        email = next(e for e in mail.outbox if user.email in e.to)
        assert 'Recent restarted referendum' in email.body
        assert 'Old restarted referendum' not in email.body

    def test_digest_does_not_include_restarted_votes_after_last_voting_day(self):
        today = timezone.localdate(FIXED_NOW)
        since = FIXED_NOW - td(days=1)
        active_until_today = Decyzja.objects.create(title='Restarted vote ending today', referendum_restart_count=1, status=Decyzja.Status.REFERENDUM, data_referendum_stop=today)
        ended_yesterday = Decyzja.objects.create(title='Restarted vote ended yesterday', referendum_restart_count=1, status=Decyzja.Status.REJECTED, data_referendum_stop=today - td(days=1))
        closed_early = Decyzja.objects.create(title='Restarted vote already closed', referendum_restart_count=1, status=Decyzja.Status.APPROVED, data_referendum_stop=today + td(days=1))
        Decyzja.objects.filter(pk__in=[active_until_today.pk, ended_yesterday.pk, closed_early.pk]).update(data_ostatniej_modyfikacji=since + td(hours=1))

        restarted_votes = Command._get_restarted_votes(since, today)

        assert [vote['title'] for vote in restarted_votes] == ['Restarted vote ending today']

    def test_digest_includes_referenda_ending_today_without_other_activity(self):
        user = self._make_active_user('ending-vote-recipient', 'ending-vote@example.com')
        today = timezone.localdate(FIXED_NOW)
        ending_today = Decyzja.objects.create(title='Referendum ending today', status=Decyzja.Status.REFERENDUM, data_referendum_stop=today)
        Decyzja.objects.create(title='Referendum ending yesterday', status=Decyzja.Status.REFERENDUM, data_referendum_stop=today - td(days=1))
        Decyzja.objects.create(title='Referendum ending tomorrow', status=Decyzja.Status.REFERENDUM, data_referendum_stop=today + td(days=1))
        Decyzja.objects.create(title='Discussion ending today', status=Decyzja.Status.DISCUSSION, data_referendum_stop=today)

        with patch('home.management.commands.send_email_digest.build_user_digest', return_value=[]):
            self._run_digest()

        email = next(email for email in mail.outbox if user.email in email.to)
        html = email.alternatives[0][0]
        assert 'Referendum ending today' in email.body
        assert f'/glosowania/details/{ending_today.pk}/' in email.body
        assert 'Referendum ending today' in html
        assert f'/glosowania/details/{ending_today.pk}/' in html
        ending_link_start = html.index('<a class="email-critical-item email-critical-link"')
        ending_link_end = html.index('</a>', ending_link_start)
        assert 'Referendum ending today' in html[ending_link_start:ending_link_end]
        assert str(_('This is the last day to vote!')) in email.body
        assert 'Referendum ending yesterday' not in email.body
        assert 'Referendum ending tomorrow' not in email.body
        assert 'Discussion ending today' not in email.body

    def test_digest_email_shows_new_discussion_status_and_argument_hint(self):
        user = self._make_active_user('discussion-digest-recipient', 'discussion-digest@example.com')
        decision = Decyzja.objects.create(title='Discussion started today', status=Decyzja.Status.DISCUSSION, data_zebrania_podpisow=timezone.localdate(FIXED_NOW))
        Decyzja.objects.filter(pk=decision.pk).update(data_ostatniej_modyfikacji=FIXED_NOW - td(hours=1))

        self._run_digest()

        email = next(email for email in mail.outbox if user.email in email.to)
        html = email.alternatives[0][0]
        with override('pl'):
            status_line = f'{_("Status")}: {Decyzja.Status.DISCUSSION.label}'
            argument_hint = str(_('You can now add arguments for and against it.'))
        assert 'Discussion started today' in email.body
        assert status_line in email.body
        assert argument_hint in email.body
        assert status_line in html
        assert argument_hint in html

    def test_digest_places_pending_team_requests_with_the_activity(self):
        coordinator = self._make_active_user('team-coordinator', 'coordinator@example.com')
        helper = self._make_active_user('team-helper', 'helper@example.com')
        helper.first_name = 'Jan'
        helper.last_name = 'Kowalski'
        helper.save(update_fields=['first_name', 'last_name'])
        approved_helper = self._make_active_user('approved-helper', 'approved@example.com')
        task = Task.objects.create(title='Digest team task', description='', created_by=coordinator, assigned_to=coordinator, phase=Task.Phase.PROPOSAL)
        TaskVote.objects.create(task=task, user=helper, value=TaskVote.Value.UP)
        TaskVote.objects.create(task=task, user=approved_helper, value=TaskVote.Value.UP)
        task.approved_helpers.add(approved_helper)
        completed_task = Task.objects.create(title='Completed team task', description='', created_by=coordinator, assigned_to=coordinator, status=Task.Status.COMPLETED)
        cancelled_task = Task.objects.create(title='Cancelled team task', description='', created_by=coordinator, assigned_to=coordinator, status=Task.Status.CANCELLED)
        TaskVote.objects.create(task=completed_task, user=helper, value=TaskVote.Value.UP)
        TaskVote.objects.create(task=cancelled_task, user=helper, value=TaskVote.Value.UP)

        with patch('home.management.commands.send_email_digest.build_user_digest', return_value=[]):
            self._run_digest()

        email = next(email for email in mail.outbox if coordinator.email in email.to)
        html = email.alternatives[0][0]
        with override('pl'):
            request_title = str(_('People who want to join your teams'))
            activity_label = str(_('Activities'))
        activity_section = f'=== {activity_label} ==='
        assert email.body.startswith('Podsumowanie aktywności')
        assert email.body.index('Podsumowanie aktywności') < email.body.index(activity_section)
        assert email.body.index(activity_section) < email.body.index('Digest team task') < email.body.index(request_title)
        assert 'Digest team task' in email.body
        assert 'JK' in email.body
        assert 'Jan Kowalski' not in email.body
        assert f'/tasks/{task.pk}/' in email.body
        assert approved_helper.username not in email.body
        assert 'Completed team task' not in email.body
        assert 'Cancelled team task' not in email.body

        title_index = html.index('<h1 class="email-title">')
        site_name_index = html.index('<p class="email-kicker">')
        activity_section_index = html.index(f'<h2 class="email-section-title">{activity_label}</h2>')
        task_title_index = html.index('Digest team task', activity_section_index)
        request_title_index = html.index(request_title, task_title_index)
        assert title_index < site_name_index < activity_section_index < task_title_index < request_title_index
        assert 'Open an activity page and approve each person' not in html
        assert 'Digest team task' in html
        assert f'/tasks/{task.pk}/' in html
        assert 'Completed team task' not in html
        assert 'Cancelled team task' not in html

    def test_digest_no_email_when_not_due(self):
        user = self._make_active_user('notdue', 'notdue@example.com')
        Uzytkownik.objects.filter(uid=user).update(email_frequency='daily', last_email_digest_at=FIXED_NOW)
        self._create_digest_post(user)

        self._run_digest()

        emails = [e for e in mail.outbox if user.email in e.to]
        assert len(emails) == 0

    def test_digest_no_email_when_frequency_never(self):
        user = self._make_active_user('never', 'never@example.com')
        Uzytkownik.objects.filter(uid=user).update(email_frequency='never')
        self._create_digest_post(user)

        self._run_digest()

        emails = [e for e in mail.outbox if user.email in e.to]
        assert len(emails) == 0

    def test_digest_updates_last_email_digest_at(self):
        user = self._make_active_user('updated', 'updated@example.com')
        past = FIXED_NOW - td(days=1)
        Uzytkownik.objects.filter(uid=user).update(email_frequency='daily', last_email_digest_at=past)
        self._create_digest_post(user)

        self._run_digest()

        profile = Uzytkownik.objects.get(uid=user)
        assert profile.last_email_digest_at > past


@pytest.mark.django_db
def test_build_user_digest_public_task_room_uses_clean_title(digest_user, another_user):
    """Public task rooms in email digest should show the clean task title, not 'Task #N: ...'."""
    task = Task.objects.create(title='Task digest clean title', description='body', created_by=another_user, status=Task.Status.ACTIVE)
    room = task.chat_room
    assert room.title == f'Task #{task.pk}: Task digest clean title'
    Message.objects.create(room=room, sender=another_user, text='Hello in task room')

    since = timezone.now() - td(hours=1)
    item = next(item for item in build_user_digest(digest_user, since) if item['content_type'] == 'room_messages' and item['room_id'] == room.pk)
    assert item['title'] == 'Task digest clean title'
    assert 'Task #' not in item['title']


@pytest.mark.django_db
def test_digest_group_document_uses_document_title(digest_user, another_user):
    post = PostFactory(title='Restricted digest document', visibility='group', author=another_user)
    post.chat_room.allowed.add(digest_user)
    Message.objects.create(room=post.chat_room, sender=another_user, text='Historical welcome text', anonymous=False)

    since = timezone.now() - td(hours=1)
    item = next(item for item in build_user_digest(digest_user, since) if item['content_type'] == 'room_messages' and item['room_id'] == post.chat_room_id)

    assert item['title'] == post.title
