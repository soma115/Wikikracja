import logging
from collections import defaultdict
from datetime import timedelta as td

from allauth.account.forms import default_token_generator as allauth_token_generator
from allauth.account.utils import user_pk_to_url_str
from django.conf import settings as s
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import IntegrityError
from django.db import connection as db_connection
from django.db import transaction as db_transaction
from django.db.models import Sum
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.timezone import localtime, now
from django.utils.translation import gettext as _
from django.utils.translation import override

from board.models import Post
from core.signals import citizen_accepted, citizen_blocked, citizen_deleted, citizen_deletion_reminder
from core.utils import build_site_url, get_site_domain, get_user_language
from obywatele.models import DEFAULT_HIDDEN_DASHBOARD_TILES, CitizenActivity, DeletionRequest, Rate, Uzytkownik
from obywatele.services import invalidate_user_sessions, publish_deletion_feedback, release_blocked_user_resources
from obywatele.views import population, required_reputation

log = logging.getLogger(__name__)

DELETION_REMINDER_DAYS = 3


def _delete_legacy_admin_log_entries(user_id):
    table_name = 'django_admin_log'
    with db_connection.cursor() as cursor:
        if table_name not in db_connection.introspection.table_names(cursor):
            return
        column_names = {column.name for column in db_connection.introspection.get_table_description(cursor, table_name)}
        if 'user_id' in column_names:
            cursor.execute(f'DELETE FROM {db_connection.ops.quote_name(table_name)} WHERE {db_connection.ops.quote_name("user_id")} = %s', [user_id])


# count_citizens command
class Command(BaseCommand):
    help = 'Count citizens\' reputation and activate/deactivate users based on reputation thresholds'

    def handle(self, *args, **options):
        ts = now().strftime('%Y-%m-%d %H:%M:%S%z')
        log.info('[%s] Starting citizen count and reputation check...', ts)

        # Clean up duplicate users FIRST
        self.cleanup_duplicate_users()

        # Count reputation for all users
        self.count_reputation()

        # Activate users with sufficient reputation
        self.activate_eligible_users()

        # Count reputation again after activations
        self.count_reputation()

        # Block users with insufficient reputation
        self.block_ineligible_users()

        # Delete inactive users after grace period
        self.delete_inactive_users()

        # Warn users whose requested deletion enters the final reminder window
        self.send_deletion_reminders()

        # Process user-requested deletions (30-day delay)
        self.process_deletion_requests()

        ts = now().strftime('%Y-%m-%d %H:%M:%S%z')
        log.info('[%s] Successfully processed citizens', ts)

    def _delete_user_account(self, user):
        with db_transaction.atomic():
            citizen_deleted.send(sender='count_citizens', user=user)
            # Delete associated profile if exists
            profile = getattr(user, 'uzytkownik', None)
            if profile:
                profile.delete()
            _delete_legacy_admin_log_entries(user.pk)
            # Delete the user
            user.delete()
            if db_connection.vendor == 'sqlite':
                db_connection.check_constraints()

    def cleanup_duplicate_users(self):
        """Remove duplicate users with the same email before processing"""
        # Find all users grouped by email (case-insensitive)
        email_to_users = defaultdict(list)
        for user in User.objects.all():
            email_to_users[user.email.lower()].append(user)

        # Process duplicates
        for email, users in email_to_users.items():
            if len(users) > 1:
                log.warning(f'Found {len(users)} users with email {email}')

                # Sort: active first, then by date_joined (newest first)
                users.sort(key=lambda u: (not u.is_active, -u.date_joined.timestamp()))

                # Keep the first one (active and newest)
                user_to_keep = users[0]
                users_to_delete = users[1:]

                log.info(f'Keeping user {user_to_keep.username} (id={user_to_keep.id}, active={user_to_keep.is_active})')

                for user in users_to_delete:
                    log.info(f'Deleting duplicate user {user.username} (id={user.id}, active={user.is_active})')
                    user_id = user.pk
                    username = user.username

                    # Notify chat cleanup receivers and delete profile/user
                    try:
                        self._delete_user_account(user)
                    except Exception as e:
                        log.error(f'Error deleting user {username} (id={user_id}): {e}')

    def count_reputation(self):
        """Count everyone's reputation from Rate model and update the Uzytkownik model"""
        for i in Uzytkownik.objects.all():
            if i.uid_id is None or not User.objects.filter(pk=i.uid_id).exists():
                log.warning(f"Deleting orphaned Uzytkownik profile id={i.id} (uid_id={i.uid_id})")
                i.delete()
                continue

            if Rate.objects.filter(kandydat=i).exists():
                reputation = Rate.objects.filter(kandydat=i).aggregate(Sum('rate'))
                i.reputation = list(reputation.values())[0]
            else:
                i.reputation = 0

            try:
                i.save()
            except IntegrityError as e:
                log.error(f"Skipping reputation update for profile id={i.id}, uid_id={i.uid_id}: {e}")

    def grant_automatic_reputation(self, new_citizen: Uzytkownik):
        """New citizen automatically gives reputation=1 to all existing active users.

        Only applies when group size is <= ACCEPTANCE * 2.
        For larger groups this mechanism is disabled.
        """
        from site_settings.params import get_param

        current_population = population()
        if current_population > get_param('acceptance') * 2:
            return
        for k in Uzytkownik.objects.filter(uid__is_active=True):
            if new_citizen == k:  # but not yourself
                continue
            obj, created = Rate.objects.update_or_create(obywatel=new_citizen, kandydat=k, defaults={'rate': '1'})
            obj.save()

    def activate_eligible_users(self):
        """Activate users with sufficient reputation.
        if i.reputation > req_rep is intentional to avoid flapping."""

        inactive_users = list(Uzytkownik.objects.filter(uid__is_active=False))
        req_rep = required_reputation()

        for i in inactive_users:
            # CRITICAL: Skip if uid is None or invalid
            if i.uid is None or i.uid_id is None or i.uid_id <= 0:
                log.warning(f'Skipping Uzytkownik id={i.id} with invalid uid_id={i.uid_id}')
                continue

            if i.reputation is None:
                log.warning(f'User {i.uid.username} has None reputation, skipping activation')
                continue

            if i.reputation > req_rep:
                log.info(f'EMAIL_DIAG trigger=count_citizens_activation_check user_id={i.uid.id} email={i.uid.email} username={i.uid.username} reputation={i.reputation} required_reputation={req_rep}')
                # Atomically activate user only if still inactive (prevents race condition)
                # This returns number of rows updated - will be 0 if user already active
                rows_updated = User.objects.filter(id=i.uid.id, is_active=False).update(is_active=True)

                # If no rows updated, user was already activated by another process
                if rows_updated == 0:
                    log.info(f'User {i.uid.username} (id={i.uid.id}) already activated by another process, skipping')
                    continue

                # User was successfully activated by THIS process
                log.info(f'ACTIVATING: user_id={i.uid.id}, email={i.uid.email}, username={i.uid.username}, uzytkownik_id={i.id}')
                i.data_przyjecia = now()
                i.reputation_blocked_at = None
                i.dashboard_hidden_tiles = list(DEFAULT_HIDDEN_DASHBOARD_TILES)
                i.save()

                CitizenActivity.objects.create(uzytkownik=i, activity_type=CitizenActivity.ActivityType.USER_ACTIVATED, description=_('Candidate has been accepted as a citizen'))

                log.info(f'ACTIVATED: user_id={i.uid.id}, email={i.uid.email}')

                self.grant_automatic_reputation(i)

                uname = str(i.uid.username)
                uemail = str(i.uid.email)

                # Get the domain from django_site table
                host = get_site_domain()
                password_url = build_site_url(reverse('account_reset_password_from_key', kwargs={'uidb36': user_pk_to_url_str(i.uid), 'key': allauth_token_generator.make_token(i.uid)}))

                with override(get_user_language(i.uid)):
                    # Get welcome email content from system post
                    welcome_post = Post.get_system_post('welcome_email')

                    if welcome_post and welcome_post.text:
                        # Use system post content with placeholders
                        try:
                            welcome_text = welcome_post.text.replace('<br>', '\n').replace('<p>', '').replace('</p>', '')
                            auth_placeholders = ('{email}', '{password}', '{login_url}', '{password_url}')
                            welcome_text = '\n'.join(line for line in welcome_text.splitlines() if not any(placeholder in line for placeholder in auth_placeholders))
                            message = welcome_text.format(username=uname, host=host).strip()
                            message += '\n\n' + _('Set your password now using the one-time link below:\n%(link)s\n\nThe link can be used only once and expires automatically.') % {'link': password_url}
                            subject = f"[{host}] {welcome_post.get_display_title()}"
                            log.info(f'Using welcome email from system post for user {uemail}')
                        except KeyError as e:
                            log.error(f'Missing placeholder in welcome email template: {e}')
                            return
                    else:
                        log.warning(f'Welcome email system post not found, skipping email for user {uemail}')
                        return

                    log.info(f'EMAIL_DIAG trigger=user_accepted_signal user_id={i.uid.id} email={uemail} username={uname} source=count_citizens.activate_eligible_users')
                    log.info(f'EMAIL_DIAG trigger=welcome_email user_id={i.uid.id} email={uemail} username={uname} source=count_citizens.activate_eligible_users subject={subject}')
                    citizen_accepted.send(sender='count_citizens', user=i.uid, recipient_email=uemail, recipient_subject=subject, recipient_body=message, sleep_before=s.EMAIL_SEND_DELAY_SECONDS)

    def block_ineligible_users(self):
        """Block users with insufficient reputation.
        if i.reputation < req_rep is intentional to avoid flapping."""
        req_rep = required_reputation()
        for i in Uzytkownik.objects.filter(uid__is_active=True):
            if i.reputation < req_rep:
                was_active = i.uid.is_active

                i.uid.is_active = False
                i.uid.save()
                invalidate_user_sessions(i.uid)
                i.reputation_blocked_at = now()
                i.save()
                release_blocked_user_resources(i.uid)
                log.info(f'Blocking user {i.uid}')

                # Banned person resets other people's reputation to Neutral
                Rate.objects.filter(obywatel=i.id).update(rate=0)

                host = get_site_domain()

                uname = str(i.uid.username)

                user_language = get_user_language(i.uid)
                with override(user_language):
                    blocked_title = _('Your account has been blocked')
                    personal_subject = '[' + host + '] ' + blocked_title
                    personal_reason = _('Your account on %(host)s has been blocked because your reputation is below the required threshold.') % {'host': host}
                    personal_reactivation = _('If your reputation rises above the required threshold again, your account will be reactivated automatically.')
                    personal_message = f'{personal_reason}\n\n{personal_reactivation}\n'
                    personal_html = render_to_string(
                        'obywatele/emails/account_alert.html', {'site_name': host, 'title': blocked_title, 'paragraphs': [personal_reason, personal_reactivation], 'language': user_language}
                    )

                    citizen_blocked.send(
                        sender='count_citizens',
                        user=i.uid,
                        recipient_subject=personal_subject,
                        recipient_body=personal_message,
                        recipient_html_body=personal_html,
                        sleep_before=s.EMAIL_SEND_DELAY_SECONDS,
                        title=_('Citizen has been banned'),
                        body=f"{_('User')} {uname} {_('has been blocked')}",
                        click_action=build_site_url('/obywatele/'),
                        tag=f'citizen-{i.uid.id}',
                        in_thread=False,
                        daemon=False,
                        strip_html=True,
                        was_previously_active=was_active,
                    )

    def send_deletion_reminders(self):
        """Email users whose requested deletion enters the final reminder window, exactly once per request."""
        reminder_window_end = now() + td(days=DELETION_REMINDER_DAYS)
        due = DeletionRequest.objects.filter(reminder_sent_at__isnull=True, scheduled_for__gt=now(), scheduled_for__lte=reminder_window_end).select_related('user')
        for dr in due:
            user = dr.user
            host = get_site_domain()
            deletion_date = localtime(dr.scheduled_for).strftime('%Y-%m-%d')
            profile_url = build_site_url(reverse('obywatele:my_profile'))
            user_language = get_user_language(user)
            try:
                with override(user_language):
                    reminder_title = _('Your account will be deleted in %(days)s days') % {'days': DELETION_REMINDER_DAYS}
                    warning = _('Your account on %(host)s is scheduled for permanent deletion on %(date)s. All your data will be permanently removed from the site.') % {'host': host, 'date': deletion_date}
                    cancellation = _('If you want to keep your account, you can cancel the deletion at any time before then in your profile settings.')
                    cancellation_label = _('Open profile settings')
                    html_body = render_to_string(
                        'obywatele/emails/account_alert.html',
                        {'site_name': host, 'title': reminder_title, 'paragraphs': [warning, cancellation], 'action_url': profile_url, 'action_label': cancellation_label, 'language': user_language},
                    )
                    citizen_deletion_reminder.send(
                        sender='count_citizens',
                        user=user,
                        recipient_email=user.email,
                        recipient_subject='[' + host + '] ' + reminder_title,
                        recipient_body=f'{warning}\n\n{cancellation}\n{profile_url}\n',
                        recipient_html_body=html_body,
                        sleep_before=s.EMAIL_SEND_DELAY_SECONDS,
                    )
                dr.reminder_sent_at = now()
                dr.save(update_fields=['reminder_sent_at'])
                log.info(f'Sent deletion reminder to user {user.username} (id={user.pk}), deletion scheduled for {deletion_date}')
            except Exception as e:
                log.exception(f'Failed to send deletion reminder to user {user.username} (id={user.pk}): {e}')

    def process_deletion_requests(self):
        """Delete accounts where the 30-day grace period has expired."""
        overdue = DeletionRequest.objects.filter(scheduled_for__lte=now()).select_related('user')
        for dr in overdue:
            user = dr.user
            user_id = user.pk
            username = user.username
            author_name = user.get_full_name() or username
            reason = dr.reason.strip() if dr.reason else ''
            publish_after_deletion = dr.publish_after_deletion
            publish_anonymously = dr.publish_anonymously
            log.info(f'Processing deletion request for user {username} (id={user_id})')
            try:
                self._delete_user_account(user)
                if reason and publish_after_deletion:
                    publish_deletion_feedback(reason, anonymous=publish_anonymously, author_name=author_name)
                log.info(f'Deleted account (user-requested): {username}')
            except Exception as e:
                log.exception(f'Failed to delete user {username} (id={user_id}, user-requested): {str(e)}')

    def delete_inactive_users(self):
        """Delete inactive users after the applicable grace period."""
        from site_settings.params import get_param

        inactive_cutoff = now() - td(days=get_param('delete_inactive_user_after'))

        inactive_users = User.objects.filter(is_active=False).exclude(deletion_request__isnull=False)
        for user in inactive_users:
            user_id = user.pk
            username = user.username
            profile = getattr(user, 'uzytkownik', None)
            inactive_since = profile.reputation_blocked_at if profile else None

            if profile and inactive_since is None and profile.data_przyjecia is not None:
                inactive_since = now()
                profile.reputation_blocked_at = inactive_since
                profile.save(update_fields=['reputation_blocked_at'])

            if inactive_since is None:
                if user.last_login is None:
                    user.last_login = now()
                    user.save(update_fields=['last_login'])
                inactive_since = user.last_login

            if inactive_since < inactive_cutoff:
                try:
                    # Finally delete the user (chat cleanup is handled by citizen_deleted receivers)
                    self._delete_user_account(user)
                    log.info(f'Deleted inactive user: {username} (id={user_id})')
                except Exception as e:
                    log.exception(f'Failed to delete user {username} (id={user_id}): {str(e)}')
