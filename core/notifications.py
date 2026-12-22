"""Domain notification receivers and the compatibility facade for notification services."""

import html

from django.dispatch import receiver
from django.utils import formats
from django.utils.translation import gettext as _

from core.notification_delivery import (
    WikikracjaPushConfig,
    _dispatch_notification,
    _fcm_ready,
    _migrate_legacy_gcm_devices,
    send_fcm_to_all_sync,
    send_fcm_to_user_sync,
    send_notification_to_all_in_thread,
    send_notification_to_all_sync,
    send_payment_due_email,
    send_payment_due_push,
    send_websocket_to_all_sync,
    send_websocket_to_user_sync,
)
from core.notification_payloads import NOTIF_LOG_TAG, _build_fcm_message, _fcm_https_url, _icon_url, build_notification
from core.notification_policy import _claim_post_update_notification, get_push_event_config
from core.notification_preferences import _PUSH_FIELDS, _push_enabled_for_user, _push_muted_for_source, _push_user_ids
from core.richtext import plain_text
from core.services.notifications import notifications_unsubscribed, unsubscribe_headers
from core.signals import (
    citizen_accepted,
    citizen_blocked,
    citizen_deletion_reminder,
    citizen_proposed,
    document_created,
    event_created,
    event_starting,
    event_updated,
    important_post_published,
    survey_created,
    survey_updated,
    task_created,
    task_helper_joined,
    task_status_changed,
    transaction_created,
    transaction_updated,
    vote_argument_added,
    vote_started,
    vote_state_changed,
)
from core.utils import build_site_url, user_initials

__all__ = [
    'NOTIF_LOG_TAG',
    'WikikracjaPushConfig',
    '_PUSH_FIELDS',
    '_build_fcm_message',
    '_claim_post_update_notification',
    '_dispatch_notification',
    '_fcm_https_url',
    '_fcm_ready',
    '_icon_url',
    '_migrate_legacy_gcm_devices',
    '_push_enabled_for_user',
    '_push_muted_for_source',
    '_push_user_ids',
    'build_notification',
    'get_push_event_config',
    'notifications_unsubscribed',
    'send_fcm_to_all_sync',
    'send_fcm_to_user_sync',
    'send_notification_to_all_in_thread',
    'send_notification_to_all_sync',
    'send_payment_due_email',
    'send_payment_due_push',
    'send_websocket_to_all_sync',
    'send_websocket_to_user_sync',
    'unsubscribe_headers',
]


@receiver(citizen_proposed)
def on_citizen_proposed(sender, candidate, proposed_by=None, **kwargs):
    """Notify opted-in users when a new candidate is proposed."""
    title = _('New citizen proposed')
    body = f'{candidate.get_full_name() or candidate.username}\n{build_site_url("/obywatele/poczekalnia/")}'
    _dispatch_notification(title, body, '/obywatele/poczekalnia/', f'citizen-proposed-{candidate.id}', push_event='citizen.proposed', ws_type='citizen.notification', send_email=False, citizen_id=candidate.id)


@receiver(citizen_accepted)
def on_citizen_accepted(sender, user, **kwargs):
    """Send a welcome email to the freshly-activated citizen."""
    kwargs.pop('signal', None)
    recipient_email = kwargs.pop('recipient_email', None) or (user.email if user else None)
    recipient_subject = kwargs.pop('recipient_subject', None)
    recipient_body = kwargs.pop('recipient_body', None)
    sleep_before = kwargs.pop('sleep_before', 0)

    if not (recipient_email and recipient_subject and recipient_body):
        return

    _dispatch_notification(
        recipient_subject,
        recipient_body,
        '',
        f'citizen-accepted-{user.id}',
        notification_type='obywatele',
        push_event='citizen.accepted',
        ws_type='citizen.notification',
        recipient_ids={user.id},
        send_email=True,
        recipient_email=recipient_email,
        recipient_user=user,
        recipient_subject=recipient_subject,
        recipient_body=recipient_body,
        transactional=True,
        sleep_before=sleep_before,
    )


@receiver(citizen_blocked)
def on_citizen_blocked(sender, user, was_previously_active=False, title=None, body=None, click_action=None, tag=None, strip_html=False, **kwargs):
    kwargs.pop('signal', None)
    if not was_previously_active:
        return

    recipient_email = kwargs.pop('recipient_email', None) or getattr(user, 'email', None)
    recipient_subject = kwargs.pop('recipient_subject', None)
    recipient_body = kwargs.pop('recipient_body', None)
    recipient_html_body = kwargs.pop('recipient_html_body', None)
    sleep_before = kwargs.pop('sleep_before', 0)

    if recipient_email and recipient_subject and recipient_body:
        _dispatch_notification(
            recipient_subject,
            recipient_body,
            '',
            f'citizen-blocked-{user.id}',
            send_push=False,
            send_websocket=False,
            send_email=True,
            recipient_email=recipient_email,
            recipient_user=user,
            recipient_html_body=recipient_html_body,
            transactional=True,
            sleep_before=sleep_before,
        )

    if not (title and body and click_action and tag):
        return

    recipient_ids = _push_user_ids('obywatele') - {user.id}
    _dispatch_notification(
        title,
        body,
        click_action,
        tag,
        notification_type='obywatele',
        push_event='citizen.blocked',
        ws_type='citizen.notification',
        send_email=False,
        in_thread=False,
        recipient_ids=recipient_ids,
        strip_html=strip_html,
        citizen_id=user.id,
    )


@receiver(citizen_deletion_reminder)
def on_citizen_deletion_reminder(sender, user, **kwargs):
    """Send the transactional reminder email before a user-requested account deletion."""
    kwargs.pop('signal', None)
    recipient_email = kwargs.pop('recipient_email', None) or getattr(user, 'email', None)
    recipient_subject = kwargs.pop('recipient_subject', None)
    recipient_body = kwargs.pop('recipient_body', None)
    recipient_html_body = kwargs.pop('recipient_html_body', None)
    sleep_before = kwargs.pop('sleep_before', 0)

    if not (recipient_email and recipient_subject and recipient_body):
        return

    _dispatch_notification(
        recipient_subject,
        recipient_body,
        '',
        f'citizen-deletion-reminder-{user.id}',
        send_push=False,
        send_websocket=False,
        send_email=True,
        recipient_email=recipient_email,
        recipient_user=user,
        recipient_html_body=recipient_html_body,
        transactional=True,
        sleep_before=sleep_before,
        raise_on_error=True,
    )


_VOTE_PUSH_EVENTS = {
    'proposed': 'vote.proposed',
    'modified': 'vote.modified',
    'discussion_started': 'vote.discussion_started',
    'started': 'vote.started',
    'approved': 'vote.approved',
    'rejected': 'vote.rejected',
    'rejected_no_signatures': 'vote.rejected_no_signatures',
    'last_day': 'vote.last_day',
    'buffer_restart': 'vote.buffer_restarted',
}


@receiver(vote_started)
@receiver(vote_state_changed)
def on_vote_notification(sender, **kwargs):
    """Dispatch vote notifications through their event-specific PUSH policy."""
    kwargs.pop('signal', None)
    kwargs.pop('decyzja', None)
    transition = kwargs.pop('transition', None)

    kwargs.setdefault('notification_type', 'glosowania')
    kwargs.setdefault('ws_type', 'vote.notification')
    kwargs.setdefault('in_thread', False)
    kwargs.setdefault('daemon', False)
    kwargs.setdefault('send_email', False)
    push_event = _VOTE_PUSH_EVENTS.get(transition)
    if push_event:
        kwargs['push_event'] = push_event
        kwargs.setdefault('send_push', True)
        kwargs.setdefault('send_websocket', True)
    else:
        kwargs['send_push'] = False
        kwargs['send_websocket'] = False

    if 'title' in kwargs and 'body' in kwargs and 'click_action' in kwargs and 'tag' in kwargs:
        _dispatch_notification(kwargs.pop('title'), kwargs.pop('body'), kwargs.pop('click_action'), kwargs.pop('tag'), **kwargs)


@receiver(vote_argument_added)
def on_vote_argument_added(sender, argument, **kwargs):
    decision = argument.decyzja
    url = build_site_url(f'/glosowania/details/{decision.id}')
    title = _('New argument added to a voting proposal')
    body = f'{decision.title}: {argument.get_argument_type_display()}\n{url}'
    _dispatch_notification(
        title,
        body,
        url,
        f'vote-argument-{argument.id}',
        notification_type='glosowania',
        push_event='vote.argument_added',
        ws_type='vote.notification',
        send_email=False,
        vote_id=decision.id,
        argument_id=argument.id,
    )


@receiver(event_created)
def on_event_created(sender, event, url, **kwargs):
    title = _('New event created')
    body = f'{event.title}\n{url}'
    _dispatch_notification(title, body, url, f'event-created-{event.id}', push_event='event.created', ws_type='event.notification', send_email=False, event_id=event.id)


@receiver(event_updated)
def on_event_updated(sender, event, url, **kwargs):
    title = _('Calendar event updated')
    body = f'{event.title}\n{url}'
    _dispatch_notification(title, body, url, f'event-updated-{event.id}', push_event='event.updated', ws_type='event.notification', send_email=False, event_id=event.id)


@receiver(event_starting)
def on_event_starting(sender, event, body=None, **kwargs):
    """Notify all active users that an event is about to start."""
    click_action = event.link or build_site_url(event.get_absolute_url())

    if body:
        notification_body = plain_text(body).replace('\xa0', ' ')
    else:
        start = formats.localize(event.start_date, use_l10n=True)
        notification_body = html.unescape(str(start)).replace('\xa0', ' ')
        if event.place:
            notification_body = f"{notification_body} | {event.place}"
        if event.description:
            description = plain_text(str(event.description)).replace('\xa0', ' ')
            notification_body = f"{notification_body}\n\n{description}"

    title = f"{event.title} — {_('starting now')}"
    _dispatch_notification(
        title,
        notification_body,
        click_action,
        f'event-{event.id}',
        notification_type='events',
        push_event='event.starting',
        ws_type='event.notification',
        email_subject=title,
        email_body=f"{notification_body}\n\n{click_action}",
        send_push=True,
        send_websocket=True,
        send_email=False,
        in_thread=False,
        event_id=event.id,
    )


@receiver(task_created)
def on_task_created(sender, task, url, **kwargs):
    """Notify opted-in users about a newly created task."""
    title = _('New activity created')
    body = f'{task.title}\n{url}'
    _dispatch_notification(title, body, url, f'task-{task.id}', notification_type='task', push_event='task.created', ws_type='task.notification', send_email=False, task_id=task.id)


@receiver(task_helper_joined)
def on_task_helper_joined(sender, task, helper, coordinator_id, **kwargs):
    """Notify the coordinator when someone volunteers to help with their task."""
    if coordinator_id == helper.id:
        return
    url = build_site_url(f'/tasks/{task.id}/')
    title = _('Someone wants to help with your activity')
    body = f'{user_initials(helper)}\n{task.title}\n{url}'
    _dispatch_notification(
        title,
        body,
        url,
        f'task-helper-{task.id}-{helper.id}',
        notification_type='task',
        push_event='task.helper_joined',
        ws_type='task.notification',
        send_email=False,
        recipient_ids={coordinator_id},
        task_id=task.id,
    )


@receiver(task_status_changed)
def on_task_status_changed(sender, task, previous_status, **kwargs):
    """Notify the coordinator when their task changes status."""
    if not task.assigned_to_id:
        return
    url = build_site_url(f'/tasks/{task.id}/')
    title = _('Activity status changed')
    body = f'{task.title}: {task.get_status_display()}\n{url}'
    _dispatch_notification(
        title,
        body,
        url,
        f'task-status-{task.id}-{task.status}',
        notification_type='task',
        push_event='task.status_changed',
        ws_type='task.notification',
        send_email=False,
        recipient_ids={task.assigned_to_id},
        task_id=task.id,
    )


@receiver(document_created)
def on_document_created(sender, post, url, **kwargs):
    title = _('New document created')
    body = f'{post.title}\n{url}'
    _dispatch_notification(title, body, url, f'document-created-{post.id}', notification_type='post', push_event='document.created', ws_type='post.notification', send_email=False, post_id=post.id)


@receiver(important_post_published)
def on_important_post_published(sender, post, url, created=False, **kwargs):
    """Notify all active users about an important board post."""
    if not created and not _claim_post_update_notification(post.id):
        return
    if created:
        title = _('Important post published')
    else:
        title = _('Important post updated')
    if post.author:
        author = post.author.get_full_name() or post.author.username
    else:
        author = _('System')
    display_title = getattr(post, 'get_display_title', None)
    display_title = display_title() if callable(display_title) else post.title
    body = f'{display_title}\n{_("by")} {author}\n{url}'
    _dispatch_notification(
        title,
        body,
        url,
        f'post-{post.id}',
        notification_type='post',
        push_event='document.important_updated' if not created else None,
        ws_type='post.notification',
        email_subject=title,
        email_body=body,
        send_push=not created,
        send_websocket=not created,
        send_email=False,
        post_id=post.id,
    )


@receiver(transaction_created)
def on_transaction_created(sender, transaction, url, **kwargs):
    title = _('New financial transaction')
    body = f'{transaction.get_type_display()}: {transaction.amount} {transaction.entity.symbol}\n{transaction.partner}\n{url}'
    _dispatch_notification(
        title, body, url, f'transaction-{transaction.id}', notification_type='bookkeeping', push_event='transaction.created', ws_type='transaction.notification', send_email=False, transaction_id=transaction.id
    )


@receiver(transaction_updated)
def on_transaction_updated(sender, transaction, url, **kwargs):
    title = _('Financial transaction updated')
    body = f'{transaction.get_type_display()}: {transaction.amount} {transaction.entity.symbol}\n{transaction.partner}\n{url}'
    _dispatch_notification(
        title,
        body,
        url,
        f'transaction-updated-{transaction.id}',
        notification_type='bookkeeping',
        push_event='transaction.updated',
        ws_type='transaction.notification',
        send_email=False,
        transaction_id=transaction.id,
    )


@receiver(survey_created)
def on_survey_created(sender, survey, url, **kwargs):
    """Notify all active users about a newly created survey."""
    title = _('New survey created')
    body = f'{survey.title}\n{url}'
    _dispatch_notification(
        title,
        body,
        url,
        f'survey-{survey.id}',
        notification_type='survey',
        push_event='survey.created',
        ws_type='survey.notification',
        email_subject=title,
        email_body=body,
        send_email=False,
        survey_id=survey.id,
    )


@receiver(survey_updated)
def on_survey_updated(sender, survey, url, **kwargs):
    title = _('Survey updated')
    body = f'{survey.title}\n{url}'
    _dispatch_notification(title, body, url, f'survey-updated-{survey.id}', notification_type='survey', push_event='survey.updated', ws_type='survey.notification', send_email=False, survey_id=survey.id)
