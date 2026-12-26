from urllib.parse import parse_qs, urlsplit

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext

from board.models import Post
from bookkeeping.models import Partner, Transaction
from chat.models import Message, MessageReadBy, Room
from core.models import FeedBookmark, ReadStatus
from core.services.feed import FEED_CACHE_KEY, generate_feed_items, generate_feed_raw, get_bookmarked_items
from events.models import Event
from glosowania.models import Argument, Decyzja
from home import views as home_views
from resources.models import Entity
from tasks.models import Task, TaskVote
from tests.factories import DecyzjaFactory, PostCategoryFactory, PostFactory, UserFactory


@pytest.fixture
def activity_user(db):
    return UserFactory(username='activity', email='activity@example.com')


@pytest.mark.django_db
def test_activity_sort_and_toggles_keep_selected_types_without_form_marker(client, activity_user):
    client.force_login(activity_user)
    response = client.get(reverse('activity'), {'type': ['post', 'task'], 'sort': 'date', 'order': 'desc', 'unread': '1', 'bookmarks': '1'})
    context = response.context

    assert parse_qs(urlsplit(context['toolbar_sort_items'][0]['url']).query) == {'type': ['post', 'task'], 'sort': ['none'], 'unread': ['1'], 'bookmarks': ['1']}
    assert parse_qs(urlsplit(context['unread_filter_url']).query) == {'type': ['post', 'task'], 'sort': ['date'], 'order': ['desc'], 'bookmarks': ['1']}
    assert parse_qs(urlsplit(context['bookmarks_filter_url']).query) == {'type': ['post', 'task'], 'sort': ['date'], 'order': ['desc'], 'unread': ['1']}


@pytest.mark.django_db
def test_activity_page_paginates_after_filters_and_keeps_query_parameters(client, activity_user, monkeypatch):
    now = timezone.now()
    items = [
        {'content_type': 'post', 'object_id': index, 'title': f'Activity {index}', 'timestamp': now - timezone.timedelta(seconds=index), 'url': f'/board/view/{index}/', 'is_read': False, 'is_bookmarked': False}
        for index in range(55)
    ]
    monkeypatch.setattr(home_views.feed_service, 'generate_feed_items', lambda user: items)
    monkeypatch.setattr(home_views.feed_service, 'get_bookmarked_items', lambda user: [])
    client.force_login(activity_user)

    response = client.get(reverse('activity'), {'filtered': '1', 'type': 'post', 'sort': 'date', 'order': 'desc', 'page': '2'})

    assert response.status_code == 200
    assert len(response.context['feed_items']) == 5
    assert response.context['page_number'] == 2
    assert response.context['num_pages'] == 2
    assert response.content.decode().count('class="tw-feed-row') == 5
    assert 'type=post' in response.content.decode()
    assert 'page=1' in response.content.decode()


@pytest.mark.django_db
def test_activity_includes_new_voting_arguments_and_invalidates_feed_cache(client, activity_user):
    author = UserFactory(username='argument_author', email='argument-author@example.com')
    decision = DecyzjaFactory(author=author, title='Argument activity proposal')
    cache.delete(FEED_CACHE_KEY)
    assert not any(item['content_type'] == 'decision' and item['description'].startswith('Argument:') for item in generate_feed_raw())

    argument = Argument.objects.create(decyzja=decision, author=author, argument_type='FOR', content='A new supporting argument')

    raw_items = generate_feed_raw()
    argument_item = next(item for item in raw_items if item['content_type'] == 'decision' and item['object_id'] == decision.pk and item.get('activity_kind') == 'argument')
    assert argument_item['argument_id'] == argument.pk
    assert 'A new supporting argument' in argument_item['description']

    client.force_login(activity_user)
    response = client.get(reverse('activity'))
    content = response.content.decode()
    assert f'data-object-id="{decision.pk}"' in content
    assert 'A new supporting argument' in content
    assert 'data-view="list"' in content
    assert 'data-view="grid"' in content
    assert 'fas fa-list' in content
    assert 'fas fa-grip' in content


@pytest.mark.django_db
def test_voting_event_bookmarks_are_independent(client, activity_user):
    decision = DecyzjaFactory(author=activity_user, title='Individually bookmarked proposal')
    arguments = [
        Argument.objects.create(decyzja=decision, author=activity_user, argument_type='FOR', content='First argument'),
        Argument.objects.create(decyzja=decision, author=activity_user, argument_type='AGAINST', content='Second argument'),
    ]
    cache.delete(FEED_CACHE_KEY)

    items = generate_feed_items(activity_user)
    decision_item = next(item for item in items if item.get('activity_kind') == 'decision' and item['object_id'] == decision.pk)
    argument_items = [item for item in items if item.get('activity_kind') == 'argument' and item['object_id'] == decision.pk]

    assert decision_item['is_bookmarked'] is False
    assert len(argument_items) == 2
    assert all(item['bookmark_content_type'] == 'decision_argument' for item in argument_items)
    assert {item['bookmark_object_id'] for item in argument_items} == {argument.pk for argument in arguments}

    client.force_login(activity_user)
    response = client.post(reverse('toggle_bookmark'), {'content_type': 'decision_argument', 'object_id': arguments[0].pk})
    assert response.status_code == 200
    assert response.json()['is_bookmarked'] is True
    response = client.post(reverse('toggle_bookmark'), {'content_type': 'decision', 'object_id': decision.pk})
    assert response.status_code == 200
    assert response.json()['is_bookmarked'] is True

    items = generate_feed_items(activity_user)
    assert next(item for item in items if item.get('activity_kind') == 'decision' and item['object_id'] == decision.pk)['is_bookmarked'] is True
    bookmarked_arguments = {item['argument_id']: item['is_bookmarked'] for item in items if item.get('activity_kind') == 'argument' and item['object_id'] == decision.pk}
    assert bookmarked_arguments == {arguments[0].pk: True, arguments[1].pk: False}
    assert FeedBookmark.objects.filter(user=activity_user, content_type='decision_argument', object_id=arguments[0].pk).exists()

    bookmarked_items = get_bookmarked_items(activity_user)
    assert {(item.get('activity_kind'), item.get('argument_id')) for item in bookmarked_items} == {('decision', None), ('argument', arguments[0].pk)}

    response = client.get(reverse('activity'))
    content = response.content.decode()
    assert 'data-bookmark-content-type="decision_argument"' in content
    assert f'data-bookmark-object-id="{arguments[0].pk}"' in content

    bookmarked = client.get(reverse('activity'), {'bookmarks': '1', 'type': 'decision', 'filtered': '1'}).context['feed_items']
    assert {(item['activity_kind'], item.get('argument_id')) for item in bookmarked} == {('decision', None), ('argument', arguments[0].pk)}


@pytest.mark.django_db
def test_old_decision_bookmark_remains_visible_outside_feed_window(client, activity_user):
    decision = DecyzjaFactory(author=activity_user, title='Older bookmarked decision')
    Decyzja.objects.filter(pk=decision.pk).update(data_ostatniej_modyfikacji=timezone.now() - timezone.timedelta(days=91))
    argument = Argument.objects.create(decyzja=decision, author=activity_user, argument_type='FOR', content='Recent argument')
    FeedBookmark.objects.create(user=activity_user, content_type='decision', object_id=decision.pk)
    cache.delete(FEED_CACHE_KEY)
    client.force_login(activity_user)

    normal_items = client.get(reverse('activity')).context['feed_items']
    voting_items = [item for item in normal_items if item['content_type'] == 'decision' and item['object_id'] == decision.pk]
    assert [(item['activity_kind'], item['argument_id']) for item in voting_items] == [('argument', argument.pk)]
    assert voting_items[0]['is_bookmarked'] is False

    bookmarked = get_bookmarked_items(activity_user)
    assert [(item['activity_kind'], item['object_id']) for item in bookmarked] == [('decision', decision.pk)]

    response = client.get(reverse('activity'), {'bookmarks': '1', 'type': 'decision', 'filtered': '1'})
    voting_items = [item for item in response.context['feed_items'] if item['content_type'] == 'decision' and item['object_id'] == decision.pk]
    assert [(item['activity_kind'], item['is_bookmarked']) for item in voting_items] == [('decision', True)]
    assert response.context['bookmark_count'] == 1

    dashboard = client.get(reverse('home'))
    assert any(item['content_type'] == 'decision' and item['object_id'] == decision.pk for item in dashboard.context['bookmarked_items'])

    ReadStatus.objects.create(user=activity_user, content_type=ReadStatus.ContentType.DECISION, object_id=decision.pk)
    unread_bookmarks = client.get(reverse('activity'), {'bookmarks': '1', 'unread': '1'}).context['feed_items']
    assert not any(item['content_type'] == 'decision' and item['object_id'] == decision.pk for item in unread_bookmarks)

    response = client.post(reverse('toggle_bookmark'), {'content_type': 'decision', 'object_id': decision.pk})
    assert response.json()['is_bookmarked'] is False
    assert get_bookmarked_items(activity_user) == []


@pytest.mark.django_db
def test_bookmarked_decision_without_modified_date_can_be_sorted(client, activity_user):
    decision = DecyzjaFactory(author=activity_user, title='Undated bookmarked decision')
    Decyzja.objects.filter(pk=decision.pk).update(data_ostatniej_modyfikacji=None)
    post = PostFactory(author=activity_user, title='Other bookmarked post')
    FeedBookmark.objects.create(user=activity_user, content_type='decision', object_id=decision.pk)
    FeedBookmark.objects.create(user=activity_user, content_type='post', object_id=post.pk)
    cache.delete(FEED_CACHE_KEY)
    client.force_login(activity_user)

    response = client.get(reverse('activity'), {'bookmarks': '1'})
    assert response.status_code == 200
    assert {item['title'] for item in response.context['feed_items'] if item['title'] in (decision.title, post.title)} == {decision.title, post.title}


@pytest.mark.django_db
def test_activity_includes_new_votes_on_actions_and_invalidates_feed_cache(client, activity_user):
    coordinator = UserFactory(username='activity_task_coordinator', email='activity-task-coordinator@example.com')
    helper = UserFactory(username='activity_task_helper', email='activity-task-helper@example.com', first_name='Jan', last_name='Kowalski')
    task = Task.objects.create(title='Activity task vote', description='Description', created_by=coordinator, assigned_to=coordinator)
    cache.delete(FEED_CACHE_KEY)
    generate_feed_raw()

    TaskVote.objects.create(task=task, user=helper, value=TaskVote.Value.UP)
    client.force_login(activity_user)
    response = client.get(reverse('activity'))

    item = next(item for item in generate_feed_raw() if item['content_type'] == 'task' and item['object_id'] == task.pk and item.get('activity_kind') == 'vote')
    assert item['vote_id'] is not None
    assert item['author'] == helper
    assert item['bookmark_content_type'] == 'task_vote'
    assert item['bookmark_object_id'] == item['vote_id']
    assert response.status_code == 200
    assert f"Jan Kowalski {gettext('Wants to help')}" in response.content.decode()


@pytest.mark.django_db
def test_action_and_each_help_vote_have_independent_bookmarks(client, activity_user):
    coordinator = UserFactory(username='bookmark_task_coordinator', email='bookmark-task-coordinator@example.com')
    helper_one = UserFactory(username='bookmark_helper_one', email='bookmark-helper-one@example.com', first_name='Jan', last_name='Kowalski')
    helper_two = UserFactory(username='bookmark_helper_two', email='bookmark-helper-two@example.com', first_name='Anna', last_name='Nowak')
    task = Task.objects.create(title='Independently bookmarked activity', description='Description', created_by=coordinator)
    Task.objects.filter(pk=task.pk).update(updated_at=timezone.now())
    vote_one = TaskVote.objects.create(task=task, user=helper_one, value=TaskVote.Value.UP)
    vote_two = TaskVote.objects.create(task=task, user=helper_two, value=TaskVote.Value.UP)
    cache.delete(FEED_CACHE_KEY)
    client.force_login(activity_user)

    response = client.get(reverse('activity'))
    assert response.status_code == 200
    content = response.content.decode()
    assert f"Jan Kowalski {gettext('Wants to help')}" in content
    assert f"Anna Nowak {gettext('Wants to help')}" in content

    response = client.post(reverse('toggle_bookmark'), {'content_type': 'task', 'object_id': task.pk})
    assert response.json() == {'success': True, 'is_bookmarked': True}
    response = client.post(reverse('toggle_bookmark'), {'content_type': 'task_vote', 'object_id': vote_one.pk})
    assert response.json() == {'success': True, 'is_bookmarked': True}
    response = client.post(reverse('toggle_bookmark'), {'content_type': 'task_vote', 'object_id': vote_two.pk})
    assert response.json() == {'success': True, 'is_bookmarked': True}
    response = client.post(reverse('toggle_bookmark'), {'content_type': 'task_vote', 'object_id': vote_one.pk})
    assert response.json() == {'success': True, 'is_bookmarked': False}

    items = generate_feed_items(activity_user)
    task_item = next(item for item in items if item['object_id'] == task.pk and item.get('activity_kind') == 'task')
    vote_items = {item['vote_id']: item for item in items if item.get('activity_kind') == 'vote' and item['object_id'] == task.pk}
    assert task_item['is_bookmarked'] is True
    assert vote_items[vote_one.pk]['is_bookmarked'] is False
    assert vote_items[vote_two.pk]['is_bookmarked'] is True


@pytest.mark.django_db
def test_old_bookmarked_help_vote_remains_available(client, activity_user):
    coordinator = UserFactory(username='old_bookmark_coordinator', email='old-bookmark-coordinator@example.com')
    helper = UserFactory(username='old_bookmark_helper', email='old-bookmark-helper@example.com', first_name='Jan', last_name='Kowalski')
    task = Task.objects.create(title='Old activity', description='Description', created_by=coordinator)
    Task.objects.filter(pk=task.pk).update(updated_at=timezone.now() - timezone.timedelta(days=91))
    vote = TaskVote.objects.create(task=task, user=helper, value=TaskVote.Value.UP)
    TaskVote.objects.filter(pk=vote.pk).update(updated_at=timezone.now() - timezone.timedelta(days=91))
    FeedBookmark.objects.create(user=activity_user, content_type='task_vote', object_id=vote.pk)
    cache.delete(FEED_CACHE_KEY)

    bookmarked_items = get_bookmarked_items(activity_user)

    assert len(bookmarked_items) == 1
    assert bookmarked_items[0]['activity_kind'] == 'vote'
    assert bookmarked_items[0]['vote_id'] == vote.pk
    assert bookmarked_items[0]['is_bookmarked'] is True


@pytest.mark.django_db
def test_event_change_and_upcoming_bookmarks_are_independent(client, activity_user):
    event = Event.objects.create(title='Independently bookmarked event', start_date=timezone.now() + timezone.timedelta(days=2), frequency='once', is_active=True)
    cache.delete(FEED_CACHE_KEY)
    client.force_login(activity_user)

    items = generate_feed_items(activity_user)
    event_items = [item for item in items if item['content_type'] == 'event' and item['object_id'] == event.pk]
    change_item = next(item for item in event_items if item['activity_kind'] == 'change')
    upcoming_item = next(item for item in event_items if item['activity_kind'] == 'upcoming')
    assert change_item['bookmark_content_type'] == 'event_change'
    assert change_item['bookmark_object_id'] == event.pk
    assert upcoming_item.get('bookmark_content_type', 'event') == 'event'

    response = client.post(reverse('toggle_bookmark'), {'content_type': 'event_change', 'object_id': event.pk})
    assert response.json() == {'success': True, 'is_bookmarked': True}
    items = generate_feed_items(activity_user)
    change_item = next(item for item in items if item['content_type'] == 'event' and item['object_id'] == event.pk and item['activity_kind'] == 'change')
    upcoming_item = next(item for item in items if item['content_type'] == 'event' and item['object_id'] == event.pk and item['activity_kind'] == 'upcoming')
    assert change_item['is_bookmarked'] is True
    assert upcoming_item['is_bookmarked'] is False

    response = client.post(reverse('toggle_bookmark'), {'content_type': 'event', 'object_id': event.pk})
    assert response.json() == {'success': True, 'is_bookmarked': True}
    response = client.post(reverse('toggle_bookmark'), {'content_type': 'event_change', 'object_id': event.pk})
    assert response.json() == {'success': True, 'is_bookmarked': False}
    items = generate_feed_items(activity_user)
    change_item = next(item for item in items if item['content_type'] == 'event' and item['object_id'] == event.pk and item['activity_kind'] == 'change')
    upcoming_item = next(item for item in items if item['content_type'] == 'event' and item['object_id'] == event.pk and item['activity_kind'] == 'upcoming')
    assert change_item['is_bookmarked'] is False
    assert upcoming_item['is_bookmarked'] is True


@pytest.mark.django_db
def test_old_bookmarked_event_change_remains_available(client, activity_user):
    event = Event.objects.create(title='Old changed event', start_date=timezone.now() + timezone.timedelta(days=2), frequency='once', is_active=True)
    Event.objects.filter(pk=event.pk).update(updated_at=timezone.now() - timezone.timedelta(days=91))
    FeedBookmark.objects.create(user=activity_user, content_type='event_change', object_id=event.pk)
    cache.delete(FEED_CACHE_KEY)

    bookmarked_items = get_bookmarked_items(activity_user)

    assert len(bookmarked_items) == 1
    assert bookmarked_items[0]['activity_kind'] == 'change'
    assert bookmarked_items[0]['object_id'] == event.pk
    assert bookmarked_items[0]['is_bookmarked'] is True


@pytest.mark.django_db
def test_activity_page_renders_read_toggle_buttons(client, activity_user):
    client.force_login(activity_user)
    category = PostCategoryFactory()
    post = PostFactory(author=activity_user, category=category, title='Activity post', text='<p>body</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())

    response = client.get(reverse('activity'))
    assert response.status_code == 200
    content = response.content.decode()
    assert 'tw-current' in content
    assert 'Aktywność' in content
    assert 'id="topbar-subtitle"' not in content
    assert '<button type="button" class="tw-feed-toggle"' in content
    assert 'data-action="read"' in content
    assert 'data-content-type="post"' in content
    assert f'data-object-id="{post.pk}"' in content
    assert f'data-activity-unread-url="{reverse("mark_unread")}"' in content


@pytest.mark.django_db
def test_activity_renders_author_avatar(client, activity_user, settings, tmp_path):
    client.force_login(activity_user)
    settings.MEDIA_ROOT = tmp_path
    activity_user.uzytkownik.avatar = SimpleUploadedFile('activity-avatar.png', b'fake-image', content_type='image/png')
    activity_user.uzytkownik.save(update_fields=['avatar'])
    post = PostFactory(author=activity_user, title='Activity avatar', text='<p>body</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())

    response = client.get(reverse('activity'))

    content = response.content.decode()
    assert 'src="/media/avatars/activity-avatar.png"' in content
    assert 'class="tw-hidden md:tw-inline"' in content


@pytest.mark.django_db
def test_activity_documents_show_subtitle_without_content(client, activity_user):
    client.force_login(activity_user)
    post = PostFactory(author=activity_user, title='Activity document', subtitle='Document subtitle', text='<p>Document content that must stay hidden</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())

    response = client.get(reverse('activity'))
    content = response.content.decode()

    assert 'Document subtitle' in content
    assert 'Document content that must stay hidden' not in content


@pytest.mark.django_db
def test_mark_as_read_and_unread_endpoints_work_for_post(client, activity_user):
    client.force_login(activity_user)
    category = PostCategoryFactory()
    post = PostFactory(author=activity_user, category=category, title='Toggle post', text='<p>body</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())

    response = client.post(reverse('mark_as_read'), {'content_type': 'post', 'object_id': post.pk})
    assert response.status_code == 200
    assert response.json()['success'] is True
    assert ReadStatus.objects.filter(user=activity_user, content_type=ReadStatus.ContentType.POST, object_id=post.pk).exists()

    response = client.post(reverse('mark_unread'), {'content_type': 'post', 'object_id': post.pk})
    assert response.status_code == 200
    assert response.json()['success'] is True
    assert not ReadStatus.objects.filter(user=activity_user, content_type=ReadStatus.ContentType.POST, object_id=post.pk).exists()


@pytest.mark.django_db
def test_finance_activity_items_can_be_marked_read_and_unread(client, activity_user):
    client.force_login(activity_user)
    asset = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, code='READ', name='Read status currency', symbol='READ')
    transaction = Transaction.objects.create(entity=asset, amount=25)

    response = client.post(reverse('mark_as_read'), {'content_type': 'transaction', 'object_id': transaction.pk})

    assert response.status_code == 200
    assert response.json()['success'] is True
    read_status = ReadStatus.objects.get(user=activity_user, content_type='transaction', object_id=transaction.pk)
    assert read_status.content_type == 'transaction'
    feed_item = next(item for item in generate_feed_items(activity_user) if item['content_type'] == 'transaction' and item['object_id'] == transaction.pk)
    assert feed_item['is_read'] is True

    response = client.post(reverse('mark_unread'), {'content_type': 'transaction', 'object_id': transaction.pk})

    assert response.status_code == 200
    assert response.json()['success'] is True
    assert not ReadStatus.objects.filter(user=activity_user, content_type='transaction', object_id=transaction.pk).exists()
    feed_item = next(item for item in generate_feed_items(activity_user) if item['content_type'] == 'transaction' and item['object_id'] == transaction.pk)
    assert feed_item['is_read'] is False


@pytest.mark.django_db
def test_activity_shows_each_chat_message_as_separate_item(client, activity_user):
    client.force_login(activity_user)
    other = UserFactory(username='activity_other', email='activity_other@example.com')
    room = Room.objects.create(title='Activity test inbox', public=True)
    messages = [
        Message.objects.create(room=room, sender=other, text='Message 0\nContinuation'),
        Message.objects.create(room=room, sender=other, text='Message 1'),
        Message.objects.create(room=room, sender=other, text='Message 2'),
    ]

    response = client.get(reverse('activity'))
    content = response.content.decode()
    chat_items = [item for item in response.context['feed_items'] if item['content_type'] == 'room_messages' and item['room_id'] == room.id]

    assert {item['object_id']: item['url'] for item in chat_items} == {message.id: f'/chat/#room_id={room.id}&message_id={message.id}' for message in messages}
    assert content.count('data-content-type="room_messages"') == len(messages)
    assert all(f'data-object-id="{message.id}"' in content for message in messages)
    assert all(f'<a href="/chat/#room_id={room.id}&amp;message_id={message.id}" data-activity-open' in content for message in messages)
    assert room.title in content
    assert f'Messages in {room.title}' not in content
    assert f'- <strong>{other.username}:' not in content
    assert 'Message 0 | Continuation' in content
    assert 'chat-message-count' not in content


@pytest.mark.django_db
def test_activity_group_document_keeps_document_title_separate_from_author(client, activity_user):
    client.force_login(activity_user)
    other = UserFactory(username='activity_random_member', email='activity-random@example.com')
    post = PostFactory(title='Restricted activity document', visibility=Post.Visibility.GROUP, author=activity_user)
    post.chat_room.allowed.add(other)
    message = Message.objects.create(room=post.chat_room, sender=activity_user, text='Historical welcome text', anonymous=False)

    item = next(item for item in generate_feed_items(activity_user) if item['content_type'] == 'room_messages' and item['object_id'] == message.pk)
    response = client.get(reverse('activity'))
    content = response.content.decode()

    assert item['title'] == post.title
    assert item['author'] == activity_user
    assert f'data-object-id="{message.pk}"' in content
    assert post.title in content


@pytest.mark.django_db
def test_activity_includes_public_guest_inbox_messages(client, activity_user):
    client.force_login(activity_user)
    inbox = Room.objects.get(system_key='inbox')
    message = Message.objects.create(room=inbox, sender=None, anonymous=True, text='From: Guest Name (guest@example.com)\nPlease contact me')

    response = client.get(reverse('activity'))
    content = response.content.decode()

    assert f'data-object-id="{message.pk}"' in content
    assert inbox.title in content
    assert 'Guest Name (guest@example.com)' in content
    assert 'Please contact me' in content


@pytest.mark.django_db
def test_activity_items_can_be_filtered_by_finances(client, activity_user):
    client.force_login(activity_user)
    asset = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, code='ACT', name='Activity currency', symbol='ACT')
    partner = Partner.objects.create(name='Activity finance partner')
    post = PostFactory(author=activity_user, title='Excluded document', text='<p>body</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())
    generate_feed_raw()
    transaction = Transaction.objects.create(entity=asset, partner=partner, amount=25)

    response = client.get(reverse('activity'), {'filtered': '1', 'type': 'transaction'})
    content = response.content.decode()

    assert f'data-object-id="{transaction.pk}"' in content
    assert partner.name in content
    assert post.title not in content
    assert 'name="type" value="transaction"' in content


@pytest.mark.django_db
def test_activity_finances_sort_and_display_by_last_modified_time(client, activity_user):
    client.force_login(activity_user)
    asset = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, code='ACT', name='Activity currency', symbol='ACT')
    partner = Partner.objects.create(name='Activity finance partner')
    latest = Transaction.objects.create(entity=asset, partner=partner, amount=20)
    previous = Transaction.objects.create(entity=asset, partner=partner, amount=10)
    now = timezone.now()
    latest_update = now - timezone.timedelta(minutes=10)
    previous_update = now - timezone.timedelta(minutes=20)
    Transaction.objects.filter(pk__in=(latest.pk, previous.pk)).update(created_date=timezone.localdate() - timezone.timedelta(days=120), updated_at=previous_update)
    Transaction.objects.filter(pk=latest.pk).update(updated_at=latest_update, payment_received_date=timezone.localdate() - timezone.timedelta(days=5))
    Transaction.objects.filter(pk=previous.pk).update(payment_received_date=timezone.localdate())
    cache.delete(FEED_CACHE_KEY)

    response = client.get(reverse('activity'), {'filtered': '1', 'type': 'transaction'})
    content = response.content.decode()
    feed_items = [item for item in response.context['feed_items'] if item['content_type'] == 'transaction']

    assert [item['object_id'] for item in feed_items] == [latest.pk, previous.pk]
    assert feed_items[0]['timestamp'] == latest_update
    timestamp = timezone.localtime(latest_update)
    full_timestamp = timestamp.strftime('%d.%m.%Y %H:%M')
    desktop_timestamp = timestamp.strftime('%d.%m %H:%M')
    assert f'title="{full_timestamp}"' in content
    assert f'aria-label="{full_timestamp}"' in content
    assert 'class="tw-feed-timestamp tw-text-xs tw-text-muted tw-whitespace-nowrap tw-hidden sm:tw-inline"' in content
    assert f'>{desktop_timestamp}</time>' in content
    assert 'class="tw-inline-flex tw-shrink-0 tw-gap-1 tw-ml-auto"' in content


@pytest.mark.django_db
def test_chat_activity_items_are_read_per_message(client, activity_user):
    client.force_login(activity_user)
    other = UserFactory(username='activity_unread', email='activity_unread@example.com')
    room = Room.objects.create(title='Activity unread inbox', public=False)
    room.allowed.add(activity_user)
    messages = [Message.objects.create(room=room, sender=other, text=f'Message {i}') for i in range(3)]

    response = client.post(reverse('mark_as_read'), {'content_type': 'room_messages', 'object_id': messages[0].id})
    assert response.status_code == 200
    assert MessageReadBy.objects.filter(message=messages[0], user=activity_user).exists()

    response = client.post(reverse('mark_unread'), {'content_type': 'room_messages', 'object_id': messages[0].id})
    assert response.status_code == 200
    assert not MessageReadBy.objects.filter(message=messages[0], user=activity_user).exists()

    # Marking one message unread does not change the read state of its siblings.
    MessageReadBy.objects.create(message=messages[1], user=activity_user)
    response = client.get(reverse('activity'))
    content = response.content.decode()
    assert f'data-object-id="{messages[0].id}"' in content
    assert f'data-object-id="{messages[1].id}"' in content


@pytest.mark.django_db
def test_chat_message_bookmarks_include_own_and_older_messages_without_private_leaks(client, activity_user):
    other = UserFactory(username='bookmark_private_member', email='bookmark-private@example.com')
    public_room = Room.objects.create(title='Message bookmark public room', public=True)
    own_message = Message.objects.create(room=public_room, sender=activity_user, text='My bookmarked message')
    Message.objects.filter(pk=own_message.pk).update(time=timezone.now() - timezone.timedelta(days=120))

    private_room = Room.objects.create(title='Message bookmark private room', public=False)
    private_room.allowed.add(other)
    private_message = Message.objects.create(room=private_room, sender=other, text='Must stay private')

    client.force_login(activity_user)
    response = client.post(reverse('toggle_bookmark'), {'content_type': 'room_messages', 'object_id': private_message.pk})
    assert response.status_code == 404
    assert not FeedBookmark.objects.filter(user=activity_user, content_type='room_messages', object_id=private_message.pk).exists()
    FeedBookmark.objects.create(user=activity_user, content_type='room_messages', object_id=private_message.pk)

    response = client.post(reverse('toggle_bookmark'), {'content_type': 'room_messages', 'object_id': own_message.pk})
    assert response.status_code == 200
    assert response.json() == {'success': True, 'is_bookmarked': True}
    cache.delete(FEED_CACHE_KEY)

    bookmarks = get_bookmarked_items(activity_user)
    assert [(item['object_id'], item['url']) for item in bookmarks] == [(own_message.pk, f'/chat/#room_id={public_room.pk}&message_id={own_message.pk}')]
    assert bookmarks[0]['is_bookmarked'] is True

    response = client.get(reverse('activity'), {'bookmarks': '1'})
    assert response.status_code == 200
    assert [item['object_id'] for item in response.context['feed_items']] == [own_message.pk]
    assert 'My bookmarked message' in response.content.decode()
    assert 'Must stay private' not in response.content.decode()


@pytest.mark.django_db
def test_toggle_bookmark_endpoint_works(client, activity_user):
    client.force_login(activity_user)
    category = PostCategoryFactory()
    post = PostFactory(author=activity_user, category=category, title='Bookmark post', text='<p>body</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())

    response = client.post(reverse('toggle_bookmark'), {'content_type': 'post', 'object_id': post.pk})
    assert response.status_code == 200
    data = response.json()
    assert data['success'] is True
    assert data['is_bookmarked'] is True
    assert FeedBookmark.objects.filter(user=activity_user, content_type='post', object_id=post.pk).exists()

    response = client.post(reverse('toggle_bookmark'), {'content_type': 'post', 'object_id': post.pk})
    assert response.status_code == 200
    data = response.json()
    assert data['success'] is True
    assert data['is_bookmarked'] is False
    assert not FeedBookmark.objects.filter(user=activity_user, content_type='post', object_id=post.pk).exists()


@pytest.mark.django_db
def test_activity_page_renders_bookmark_toggle_buttons(client, activity_user):
    client.force_login(activity_user)
    category = PostCategoryFactory()
    post = PostFactory(author=activity_user, category=category, title='Bookmark visible post', text='<p>body</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())

    response = client.get(reverse('activity'))
    assert response.status_code == 200
    content = response.content.decode()
    assert 'data-action="bookmark"' in content
    assert 'data-bookmark-content-type="post"' in content
    assert f'data-bookmark-object-id="{post.pk}"' in content
    assert f'data-activity-bookmark-url="{reverse("toggle_bookmark")}"' in content


@pytest.mark.django_db
def test_activity_row_uses_an_item_link_and_localized_timestamp(client, activity_user):
    client.force_login(activity_user)
    category = PostCategoryFactory()
    post = PostFactory(author=activity_user, category=category, title='Linked activity post', text='<p>body</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())

    response = client.get(reverse('activity'))
    assert response.status_code == 200
    content = response.content.decode()
    assert '<div class="tw-feed-row' in content
    assert f'data-object-id="{post.pk}"' in content
    item = next(item for item in response.context["feed_items"] if item["object_id"] == post.pk)
    assert f'<a href="{item["url"]}" data-activity-open' in content
    timestamp = timezone.localtime(item["timestamp"])
    full_timestamp = timestamp.strftime("%d.%m.%Y %H:%M")
    desktop_timestamp = timestamp.strftime("%d.%m %H:%M")
    assert f'title="{full_timestamp}"' in content
    assert f'aria-label="{full_timestamp}"' in content
    assert 'class="tw-feed-timestamp tw-text-xs tw-text-muted tw-whitespace-nowrap tw-hidden sm:tw-inline"' in content
    assert f'>{desktop_timestamp}</time>' in content


@pytest.mark.django_db
def test_mark_all_read_endpoint_works(client, activity_user):
    client.force_login(activity_user)
    category = PostCategoryFactory()
    post = PostFactory(author=activity_user, category=category, title='Mark all post', text='<p>body</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())

    response = client.post(reverse('mark_all_read'))
    assert response.status_code == 200
    data = response.json()
    assert data['success'] is True
    assert data['marked_count'] >= 1
    assert ReadStatus.objects.filter(user=activity_user, content_type=ReadStatus.ContentType.POST, object_id=post.pk).exists()


@pytest.mark.django_db
def test_mark_all_read_endpoint_respects_activity_content_type_filter(client, activity_user):
    client.force_login(activity_user)
    asset = Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, code='FILTERED', name='Filtered currency', symbol='FILTERED')
    partner = Partner.objects.create(name='Filtered finance partner')
    transaction = Transaction.objects.create(entity=asset, partner=partner, amount=25)
    post = PostFactory(author=activity_user, title='Unfiltered document', text='<p>body</p>')
    Post.objects.filter(pk=post.pk).update(updated=timezone.now())
    cache.delete(FEED_CACHE_KEY)

    response = client.post(reverse('mark_all_read') + '?filtered=1&type=transaction')

    assert response.status_code == 200
    assert response.json()['success'] is True
    assert ReadStatus.objects.filter(user=activity_user, content_type='transaction', object_id=transaction.pk).exists()
    assert not ReadStatus.objects.filter(user=activity_user, content_type='post', object_id=post.pk).exists()


@pytest.mark.django_db
def test_activity_filter_unread_and_bookmarks_intersection(client, activity_user):
    client.force_login(activity_user)
    category = PostCategoryFactory()
    post_unread_bookmarked = PostFactory(author=activity_user, category=category, title='Unread bookmarked', text='<p>body</p>')
    post_unread = PostFactory(author=activity_user, category=category, title='Unread not bookmarked', text='<p>body</p>')
    post_bookmarked = PostFactory(author=activity_user, category=category, title='Read bookmarked', text='<p>body</p>')
    post_read = PostFactory(author=activity_user, category=category, title='Read not bookmarked', text='<p>body</p>')
    for post in [post_unread_bookmarked, post_unread, post_bookmarked, post_read]:
        Post.objects.filter(pk=post.pk).update(updated=timezone.now())

    ReadStatus.objects.create(user=activity_user, content_type=ReadStatus.ContentType.POST, object_id=post_bookmarked.pk)
    ReadStatus.objects.create(user=activity_user, content_type=ReadStatus.ContentType.POST, object_id=post_read.pk)

    FeedBookmark.objects.create(user=activity_user, content_type='post', object_id=post_unread_bookmarked.pk)
    FeedBookmark.objects.create(user=activity_user, content_type='post', object_id=post_bookmarked.pk)

    response = client.get(reverse('activity'), {'unread': '1', 'bookmarks': '1'})
    content = response.content.decode()
    assert 'Unread bookmarked' in content
    assert 'Unread not bookmarked' not in content
    assert 'Read bookmarked' not in content
    assert 'Read not bookmarked' not in content


@pytest.mark.django_db
def test_activity_filter_unread_by_content_type(client, activity_user):
    client.force_login(activity_user)
    category = PostCategoryFactory()
    post_unread = PostFactory(author=activity_user, category=category, title='Unread post', text='<p>body</p>')
    DecyzjaFactory(author=activity_user, title='Unread decision')
    Post.objects.filter(pk=post_unread.pk).update(updated=timezone.now())

    response = client.get(reverse('activity'), {'unread': '1', 'type': 'post', 'filtered': '1'})
    content = response.content.decode()
    assert 'Unread post' in content
    assert 'Unread decision' not in content


@pytest.mark.django_db
def test_activity_filter_bookmarks_by_content_type(client, activity_user):
    client.force_login(activity_user)
    category = PostCategoryFactory()
    post_bookmarked = PostFactory(author=activity_user, category=category, title='Bookmarked post', text='<p>body</p>')
    decision_bookmarked = DecyzjaFactory(author=activity_user, title='Bookmarked decision')
    Post.objects.filter(pk=post_bookmarked.pk).update(updated=timezone.now())

    FeedBookmark.objects.create(user=activity_user, content_type='post', object_id=post_bookmarked.pk)
    FeedBookmark.objects.create(user=activity_user, content_type='decision', object_id=decision_bookmarked.pk)

    response = client.get(reverse('activity'), {'bookmarks': '1', 'type': 'post', 'filtered': '1'})
    content = response.content.decode()
    assert 'Bookmarked post' in content
    assert 'Bookmarked decision' not in content


@pytest.mark.django_db
def test_activity_filter_form_preserves_unread_and_bookmarks(client, activity_user):
    client.force_login(activity_user)
    response = client.get(reverse('activity'), {'unread': '1', 'bookmarks': '1'})
    content = response.content.decode()
    assert '<input type="hidden" name="unread" value="1">' in content
    assert '<input type="hidden" name="bookmarks" value="1">' in content
