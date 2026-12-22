"""Send email activity digests to users whose digest frequency is due."""

import html
import logging
import re
from datetime import datetime
from datetime import timedelta as td

from django.conf import settings as s
from django.contrib.auth import get_user_model
from django.db.models import F, Q
from django.template.defaultfilters import linebreaksbr
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import formats, timezone
from django.utils.html import escape, mark_safe
from django.utils.translation import gettext_lazy as _
from django.utils.translation import override

from bookkeeping.models import PaymentDue, Transaction
from core.richtext import one_line_snippet, strip_tags
from core.services.feed import build_user_digest
from core.services.notifications import build_unsubscribe_url, unsubscribe_headers
from core.utils import build_site_url, get_site_domain, get_user_language, user_display_name, user_initials
from glosowania.models import Decyzja
from home.notification_queue import enqueue_email_digest
from home.templatetags.feed_filters import content_type_label
from tasks.models import Task, TaskVote
from zzz.management.base_command import TranslatedCommand

log = logging.getLogger(__name__)

DIGEST_SEND_HOUR = 8
DIGEST_SEND_MINUTE = 0
MAX_CONSECUTIVE_NEWLINES = 2


def _collapse_excess_newlines(text: str) -> str:
    """Keep at most one empty line in digest text."""
    normalized = text.replace('\r\n', '\n').replace('\r', '\n')
    return re.sub(r'\n{%d,}' % (MAX_CONSECUTIVE_NEWLINES + 1), '\n' * MAX_CONSECUTIVE_NEWLINES, normalized)


def _period_start(now: datetime, frequency: str) -> datetime:
    """Return the start of the current digest period at 08:00 local time."""
    base = now.replace(hour=DIGEST_SEND_HOUR, minute=DIGEST_SEND_MINUTE, second=0, microsecond=0)
    if frequency == 'daily':
        return base
    if frequency == 'weekly':
        return base - td(days=(base.weekday() - 5) % 7)
    if frequency == 'monthly':
        return base.replace(day=1)
    return base


def _is_digest_due(profile, now: datetime) -> bool:
    """Check whether the user is due for a digest at the given time."""
    if profile.email_frequency == 'never':
        return False

    period_start = _period_start(now, profile.email_frequency)
    if now < period_start:
        return False

    last = profile.last_email_digest_at
    return not last or last < period_start


def _format_timestamp(ts: datetime) -> str:
    """Format a digest item timestamp; include year when it differs from now."""
    if not ts:
        return ''
    now = timezone.now()
    fmt = '%d.%m.%Y %H:%M' if ts.year != now.year else '%d.%m %H:%M'
    return ts.strftime(fmt)


def _format_event_timestamp(ts: datetime) -> str:
    """Format an event timestamp, explicitly calling out the start time."""
    if not ts:
        return ''
    now = timezone.now()
    fmt = '%d.%m.%Y o %H:%M' if ts.year != now.year else '%d.%m o %H:%M'
    return ts.strftime(fmt)


def _build_sections_html(sections: list[dict]) -> str:
    """Build the inner HTML for all digest sections as a marked-safe string."""
    parts = []
    for section in sections:
        parts.append(f'<h2 class="email-section-title">{escape(section["label"])}</h2>')
        for item in section['items']:
            parts.append(f'<a class="email-item-link" href="{escape(item["url"])}"><div class="email-item">')
            parts.append(f'<span class="email-item-title">{escape(item["title"])}</span>')
            parts.append(f'<span class="email-item-meta">&nbsp;[{escape(item["timestamp"])}]</span>')
            if item['meta']:
                parts.append(f'<span class="email-item-count">&nbsp;({escape(item["meta"])})</span>')
            if item.get('team_requests'):
                request_label = escape(_('People who want to join your teams'))
                helper_names = escape(', '.join(item['team_requests']))
                parts.append(f'<p class="email-item-desc"><strong>{request_label}:</strong> {helper_names}</p>')
            if item['description_html']:
                parts.append(f'<p class="email-item-desc">{item["description_html"]}</p>')
            parts.append('</div></a>')
    return mark_safe(''.join(parts))


class Command(TranslatedCommand):
    help = 'Send email activity digests to users whose frequency is due'

    def run(self, *args, **options):
        User = get_user_model()
        now = timezone.localtime(timezone.now())

        profiles = (
            User.objects.filter(is_active=True, uzytkownik__isnull=False, uzytkownik__notifications_unsubscribed_at__isnull=True)
            .select_related('uzytkownik')
            .exclude(uzytkownik__email_frequency='never')
            .order_by('id')
        )

        sent_or_queued = 0
        skipped = 0
        ending_votes = self._get_referenda_ending_today(timezone.localdate(now))

        for user in profiles:
            profile = user.uzytkownik

            if not _is_digest_due(profile, now):
                continue

            since = profile.last_email_digest_at or now
            today = timezone.localdate(now)
            restarted_votes = self._get_restarted_votes(since, today)
            team_requests = self._get_pending_team_requests(user)
            payment_dues = self._get_unpaid_payment_dues(user, today)
            items = build_user_digest(user, since)

            if not items and not restarted_votes and not ending_votes and not team_requests and not payment_dues:
                profile.last_email_digest_at = now
                profile.save(update_fields=['last_email_digest_at'])
                skipped += 1
                log.info(f'No digest items for user {user.id}; skipping')
                continue

            with override(get_user_language(user)):
                context = self._build_digest_context(user, items, restarted_votes, team_requests, ending_votes=ending_votes, payment_dues=payment_dues)
                subject = _('[{HOST}] Activity digest').format(HOST=self.host)
                text = _collapse_excess_newlines(render_to_string('emails/digest.txt', context))
                html = render_to_string('emails/digest.html', context)

            try:
                if s.DIGEST_EMAIL_QUEUE_ENABLED:
                    period_key = _period_start(now, profile.email_frequency).isoformat()
                    job_id = enqueue_email_digest(user_id=user.pk, subject=subject, body=text, html_body=html, headers=unsubscribe_headers(user), digest_at=now.isoformat(), period_key=period_key)
                    log.info(f'Queued digest job {job_id} for user {user.id}')
                else:
                    from zzz.email import send_bulk_email_in_thread

                    send_bulk_email_in_thread(
                        [user.email],
                        subject,
                        text,
                        html_message=html,
                        headers=unsubscribe_headers(user),
                        fail_silently=True,
                        sleep_before=0,
                        per_recipient_sleep=s.EMAIL_SEND_DELAY_SECONDS,
                        raise_on_error=False,
                        daemon=False,
                    ).join()

                    profile.last_email_digest_at = now
                    profile.save(update_fields=['last_email_digest_at'])

                sent_or_queued += 1
                if not s.DIGEST_EMAIL_QUEUE_ENABLED:
                    log.info(f'Sent digest to user {user.id} ({user.email}); {len(items)} activity items and {len(team_requests)} pending team requests')
            except Exception as e:
                log.error(f'Failed to process digest for user {user.id}: {e}', exc_info=True)

        log.info(f'Digest run finished: sent_or_queued={sent_or_queued}, skipped={skipped}, now={now}')

    @staticmethod
    def _get_unpaid_payment_dues(user, today):
        return list(
            PaymentDue.objects.filter(Q(debtor=user) | Q(debtor__isnull=True, treasurer=user), due_date__lte=today, cancelled_at__isnull=True)
            .filter(Q(payment_transaction__isnull=True) | Q(payment_transaction__status=Transaction.Status.PLANNED))
            .select_related('entity', 'payment_transaction')
            .order_by('due_date', 'pk')
        )

    @staticmethod
    def _get_pending_team_requests(user):
        """Return willing helpers who have not been approved by this coordinator."""
        votes = (
            TaskVote.objects.filter(task__assigned_to=user, task__status=Task.Status.ACTIVE, user__is_active=True, value=TaskVote.Value.UP)
            .exclude(user=user)
            .exclude(task__approved_helpers=F('user_id'))
            .select_related('task', 'user')
            .order_by('task__title', 'user__username', 'pk')
        )
        return [
            {
                'task_id': vote.task_id,
                'helper_name': user_initials(vote.user),
                'task_title': one_line_snippet(vote.task.title, 200),
                'timestamp': vote.updated_at,
                'url': reverse('tasks:detail', args=[vote.task_id]),
            }
            for vote in votes
        ]

    @staticmethod
    def _get_restarted_votes(since, today):
        """Return active restarted referenda through their final voting day."""
        return [
            {'title': decision.title or _('Untitled referendum'), 'url': build_site_url(f'/glosowania/details/{decision.pk}/')}
            for decision in Decyzja.objects.filter(referendum_restart_count__gt=0, status=Decyzja.Status.REFERENDUM, data_referendum_stop__gte=today, data_ostatniej_modyfikacji__gte=since).order_by(
                '-data_ostatniej_modyfikacji', 'pk'
            )
        ]

    @staticmethod
    def _get_referenda_ending_today(today):
        """Return active referenda whose final voting day is today."""
        return [
            {'title': decision.title or _('Untitled referendum'), 'url': build_site_url(f'/glosowania/details/{decision.pk}/')}
            for decision in Decyzja.objects.filter(status=Decyzja.Status.REFERENDUM, data_referendum_stop=today).order_by('title', 'pk')
        ]

    def _build_digest_context(self, user, items, restarted_votes=None, team_requests=None, ending_votes=None, payment_dues=None):
        since_dt = user.uzytkownik.last_email_digest_at
        since_str = since_dt.strftime('%d.%m.%Y %H:%M') if since_dt else '-'
        payment_reminders = []
        for due in payment_dues or []:
            transaction = due.transaction
            detail_url = reverse('bookkeeping:transaction_detail', kwargs={'pk': transaction.pk}) if transaction else reverse('bookkeeping:payment_due_detail', kwargs={'pk': due.pk})
            payment_reminders.append(
                {
                    'title': due.name,
                    'amount': formats.number_format(due.amount, decimal_pos=due.entity.decimal_places),
                    'symbol': due.entity.symbol,
                    'due_date': formats.date_format(due.due_date, 'DATE_FORMAT'),
                    'is_overdue': due.due_date < timezone.localdate(),
                    'url': build_site_url(detail_url),
                }
            )

        requests_by_task = {}
        for request in team_requests or []:
            requests_by_task.setdefault(request['task_id'], []).append(request)

        digest_items = [dict(item) for item in items]
        included_task_ids = set()
        for item in digest_items:
            task_id = item.get('object_id') if item.get('content_type') == 'task' else None
            if task_id in requests_by_task:
                item['team_requests'] = list(dict.fromkeys(request['helper_name'] for request in requests_by_task[task_id]))
                included_task_ids.add(task_id)

        for task_id, requests in requests_by_task.items():
            if task_id in included_task_ids:
                continue
            request = requests[0]
            digest_items.append(
                {
                    'content_type': 'task',
                    'object_id': task_id,
                    'title': request['task_title'],
                    'url': request['url'],
                    'timestamp': max(item['timestamp'] for item in requests),
                    'description': '',
                    'team_requests': list(dict.fromkeys(item['helper_name'] for item in requests)),
                }
            )

        by_type = {}
        for item in digest_items:
            by_type.setdefault(item['content_type'], []).append(item)

        sections = []
        for content_type, type_items in by_type.items():
            section_label = _('Activities') if content_type == 'task' else content_type_label(content_type)
            section = {'label': str(section_label), 'items': []}
            for item in type_items:
                title = item['title'] or '—'
                author = item.get('author')
                if author and content_type != 'citizen':
                    title = f'{title} — {user_initials(author)}'

                update_count = item.get('update_count', 1)
                meta = ''
                if content_type == 'room_messages':
                    if item.get('is_mentioned'):
                        title = f'[{_("mentioned you")}] {title}'
                    if update_count > 1:
                        meta = f'{update_count} {_("messages")}'
                elif update_count > 1:
                    meta = f'{update_count} {_("updates")}'

                raw_description = item.get('description') or ''
                if content_type == 'room_messages':
                    description = one_line_snippet(raw_description, 120)
                else:
                    description = html.unescape(strip_tags(str(raw_description or ''))).strip()
                if content_type == 'citizen' and author:
                    description = description.replace(user_display_name(author), user_initials(author))
                if content_type == 'decision':
                    status_label = Decyzja.Status(item['status']).label if item.get('status') is not None else item.get('status_label')
                    if status_label:
                        status_description = f'{_("Status")}: {status_label}'
                        discussion_started_on = item.get('discussion_started_on')
                        if item.get('status') == Decyzja.Status.DISCUSSION and discussion_started_on and since_dt and discussion_started_on >= timezone.localdate(since_dt):
                            status_description = f'{status_description}\n{_("You can now add arguments for and against it.")}'
                        description = f'{status_description}\n{description}' if description else status_description
                description = _collapse_excess_newlines(description)

                section['items'].append(
                    {
                        'title': title,
                        'url': build_site_url(item['url']),
                        'timestamp': _format_event_timestamp(item.get('timestamp')) if content_type == 'event' else _format_timestamp(item.get('timestamp')),
                        'description': description,
                        'description_html': linebreaksbr(description) if description else '',
                        'meta': meta,
                        'team_requests': item.get('team_requests', []),
                    }
                )
            sections.append(section)

        return {
            'user': user,
            'site_name': get_site_domain(),
            'title': _('Activity digest'),
            'digest_intro': _('Activity digest since %(date)s') % {'date': since_str},
            'restarted_votes': restarted_votes or [],
            'restarted_votes_title': _('Important: voting was restarted after a technical failure'),
            'restarted_votes_intro': _('Votes cast before the failure were lost and these referenda have started again. Please vote again:'),
            'ending_votes': ending_votes or [],
            'ending_votes_title': _('This is the last day to vote!'),
            'payment_reminders': payment_reminders,
            'payment_reminders_title': _('Important: unpaid membership payments'),
            'payment_reminders_intro': _('Please settle the following membership payments:'),
            'payment_reminders_overdue': _('Overdue'),
            'team_requests_title': _('People who want to join your teams'),
            'no_activity_text': _('No activity in this section.'),
            'manage_button_text': _('Manage email notifications'),
            'unsubscribe_text': _('Unsubscribe from all notifications'),
            'since': since_str,
            'settings_url': build_site_url('/obywatele/settings/'),
            'unsubscribe_url': build_unsubscribe_url(user),
            'sections': sections,
            'sections_html': _build_sections_html(sections),
            'theme': getattr(user, 'uzytkownik', None) and user.uzytkownik.theme or 'auto',
        }
