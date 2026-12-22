import atexit
import logging
import os
import sys
import tempfile
import threading
import time
from datetime import timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

from core.sqlite import wal_size

log = logging.getLogger(__name__)

# Needed in case chat_rooms and count_citizens run concurrently. Both writing a lot to database.
_db_lock = threading.Lock()

# Global variables keep the scheduler singleton and its inter-process lock alive.
_scheduler = None
_scheduler_lock = threading.Lock()
_scheduler_lock_fd = None

SCHEDULER_JOB_INTERVAL_MINUTES = 10


def get_scheduler_lock_path():
    """Return the file used to keep one scheduler process per instance."""
    return os.getenv('SCHEDULER_LOCK_FILE', os.path.join(tempfile.gettempdir(), 'wikikracja_scheduler.lock'))


def _acquire_scheduler_lock(lock_file_path):
    """Acquire a non-blocking process lock and keep its descriptor open."""
    lock_fd = None
    try:
        lock_fd = open(lock_file_path, 'a+')
        if os.name == 'nt':
            import msvcrt

            lock_fd.seek(0)
            lock_fd.write('1')
            lock_fd.flush()
            lock_fd.seek(0)
            msvcrt.locking(lock_fd.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return lock_fd
    except (IOError, OSError):
        if lock_fd is not None:
            lock_fd.close()
        return None


def should_start_scheduler():
    """Return whether the current process is an allowed scheduler process."""
    if os.getenv('SCHEDULER_ENABLED', '').lower() != 'true':
        return False
    command = sys.argv[1] if len(sys.argv) > 1 else ''
    if command == 'run_scheduler':
        return True
    return command == 'runserver' and os.getenv('RUN_MAIN') == 'true'


def _parse_instance_number(instance_label):
    """Parse the SCHEDULER_INSTANCE label, falling back to instance-1 offsets."""
    try:
        prefix, number = instance_label.rsplit('-', 1)
        instance_number = int(number)
        if prefix != 'instance' or instance_number < 1:
            raise ValueError
    except (AttributeError, ValueError):
        log.warning('Invalid SCHEDULER_INSTANCE=%r; using instance-1 offsets', instance_label)
        instance_number = 1
    return instance_number


def _get_staggered_minute_fields(instance_label):
    """Return ten-minute cron fields for count_citizens and chat_rooms."""
    instance_number = _parse_instance_number(instance_label)
    count_offset = (instance_number - 1) % SCHEDULER_JOB_INTERVAL_MINUTES
    chat_rooms_offset = (count_offset + SCHEDULER_JOB_INTERVAL_MINUTES // 2) % SCHEDULER_JOB_INTERVAL_MINUTES

    def minute_field(offset):
        return ','.join(str(minute) for minute in range(offset, 60, SCHEDULER_JOB_INTERVAL_MINUTES))

    return {'count_citizens': minute_field(count_offset), 'chat_rooms': minute_field(chat_rooms_offset)}


def _get_locality_import_stagger(instance_label):
    """Spread the monthly catalog import across instances on the first night of the month.

    Instances start at 03:00 plus seven minutes per instance number, so fourteen
    instances finish before 04:31 and never download from GeoNames at once.
    """
    offset = (_parse_instance_number(instance_label) - 1) * 7
    return {'hour': 3 + offset // 60, 'minute': offset % 60}


def start_scheduler():
    """Start the process-local scheduler once when this process is allowed to run it."""
    global _scheduler
    with _scheduler_lock:
        if _scheduler is not None and _scheduler.running:
            return _scheduler
        if not should_start_scheduler():
            return None
        _scheduler = _start_scheduler()
        atexit.register(stop_scheduler)
        return _scheduler


def _start_scheduler():
    """
    Start APScheduler to run management commands on schedule.
    Uses file-based lock to ensure only one scheduler instance runs across multiple workers.
    Replaces cron jobs:
    - 30 8 * * * -> send_email_digest
    - chat_rooms -> every 10 minutes, staggered by instance
    - 5 8 * * * -> vote
    - count_citizens -> every 10 minutes, staggered by instance
    - 2 * * * * -> update_site (every hour)
    - 15 8 * * * -> process_payment_reminders
    - 0 4 * * * -> analyze_transcription
    - monthly on day 1, staggered from 03:00 -> import_localities --download
    - once at startup when the catalog is empty -> import_localities bootstrap
    """
    global _scheduler_lock_fd

    instance_label = os.getenv('SCHEDULER_INSTANCE', 'instance-1')
    lock_file_path = get_scheduler_lock_path()
    _scheduler_lock_fd = _acquire_scheduler_lock(lock_file_path)
    if _scheduler_lock_fd is None:
        log.info('Scheduler already running in another worker/process - skipping initialization path=%s instance=%s pid=%s', lock_file_path, instance_label, os.getpid())
        return None
    log.info('Acquired scheduler lock path=%s instance=%s pid=%s', lock_file_path, instance_label, os.getpid())

    scheduler = BackgroundScheduler(timezone=settings.TIME_ZONE)
    minute_fields = _get_staggered_minute_fields(instance_label)

    # Spread the database-heavy jobs across instances while preserving their cadence.
    scheduler.add_job(run_chat_rooms, trigger=CronTrigger(minute=minute_fields['chat_rooms']), id='chat_rooms', name='Create/Delete/Archive chat rooms', replace_existing=True)
    log.info('Scheduled job: chat_rooms every 10 minutes at minutes %s', minute_fields['chat_rooms'])

    scheduler.add_job(run_analyze_transcription, trigger=CronTrigger(hour=4, minute=0), id='analyze_transcription', name='Analyze latest meeting transcript', replace_existing=True)
    log.info('Scheduled job: analyze_transcription at 04:00 daily')

    # Vote - runs daily at 08:05
    scheduler.add_job(run_vote, trigger=CronTrigger(hour=8, minute=5), id='vote', name='Process voting and create 1-to-1 rooms', replace_existing=True)
    log.info("Scheduled job: vote at 08:05 daily")

    scheduler.add_job(run_delete_archived_posts, trigger=CronTrigger(hour=8, minute=10), id='delete_archived_posts', name='Delete expired archived documents', replace_existing=True)
    log.info("Scheduled job: delete_archived_posts at 08:10 daily")

    scheduler.add_job(run_process_payment_reminders, trigger=CronTrigger(hour=8, minute=15), id='process_payment_reminders', name='Generate payment periods and send payment reminders', replace_existing=True)
    log.info("Scheduled job: process_payment_reminders at 08:15 daily")

    # Email activity digest - runs after daily processing and payment reminders
    scheduler.add_job(run_send_email_digest, trigger=CronTrigger(hour=8, minute=30), id='send_email_digest', name='Send email activity digests', replace_existing=True)
    log.info("Scheduled job: send_email_digest at 08:30 daily")

    # Count citizens - staggered separately from chat room maintenance.
    scheduler.add_job(run_count_citizens, trigger=CronTrigger(minute=minute_fields['count_citizens']), id='count_citizens', name='Count citizens and manage reputation', replace_existing=True)
    log.info('Scheduled job: count_citizens every 10 minutes at minutes %s', minute_fields['count_citizens'])

    # Update site - runs every hour
    scheduler.add_job(run_update_site, trigger=CronTrigger(minute=2), id='update_site', name='Update Site domain and name from environment variables', replace_existing=True)
    log.info("Scheduled job: update_site every hour")

    # Check for events starting every minute
    scheduler.add_job(run_meeting_notification, trigger=CronTrigger(minute='*'), id='meeting_notification', name='Send notification when event starts', replace_existing=True)

    # Locality catalog refresh - monthly on the first night, staggered by instance
    import_stagger = _get_locality_import_stagger(instance_label)
    scheduler.add_job(
        run_import_localities,
        trigger=CronTrigger(day=1, hour=import_stagger['hour'], minute=import_stagger['minute']),
        id='import_localities',
        name='Refresh the GeoNames locality catalog',
        replace_existing=True,
    )
    log.info('Scheduled job: import_localities monthly at %02d:%02d on day 1', import_stagger['hour'], import_stagger['minute'])

    # One-off bootstrap: a fresh or restored database gets its first import at startup
    scheduler.add_job(run_import_localities_if_catalog_empty, run_date=timezone.now() + timedelta(minutes=2), id='import_localities_bootstrap', name='Bootstrap empty locality catalog')

    scheduler.start()
    command = sys.argv[1] if len(sys.argv) > 1 else ''
    log.info('APScheduler started successfully instance=%s pid=%s command=%s', instance_label, os.getpid(), command)

    return scheduler


def stop_scheduler():
    """Stop the process-local scheduler and release its file lock."""
    global _scheduler, _scheduler_lock_fd
    with _scheduler_lock:
        if _scheduler is not None and _scheduler.running:
            _scheduler.shutdown(wait=False)
        _scheduler = None
        if _scheduler_lock_fd is not None:
            _scheduler_lock_fd.close()
            _scheduler_lock_fd = None


def run_meeting_notification():
    """Send push and WebSocket notifications for events that are starting now."""
    from datetime import timedelta

    from django.utils import timezone
    from django.utils.translation import gettext_lazy as _

    from events.models import Event
    from events.services import notify_event_starting

    now = timezone.now()
    start_of_minute = now.replace(second=0, microsecond=0)
    end_of_minute = start_of_minute + timedelta(minutes=1)

    starting_occurrences = []
    one_time_events = Event.objects.filter(is_active=True, frequency='once', start_date__gte=start_of_minute, start_date__lt=end_of_minute)
    starting_occurrences.extend((event, event.start_date) for event in one_time_events)

    recurring_events = Event.objects.filter(is_active=True, frequency__in=('daily', 'weekly', 'monthly', 'monthly_ordinal', 'yearly'), start_date__lt=end_of_minute)
    for event in recurring_events:
        starting_occurrences.extend((event, occurrence) for occurrence in event.get_occurrences(start_of_minute, end_of_minute) if occurrence < end_of_minute)

    if not starting_occurrences:
        return  # Silent return - no events starting this minute

    starting_occurrences.sort(key=lambda item: item[1])
    for event, occurrence in starting_occurrences:
        try:
            # Format detailed notification body (time, place, description)
            event_time = timezone.localtime(occurrence).strftime('%H:%M')
            body_parts = [f"{_('Time')}: {event_time}"]

            if event.place:
                body_parts.append(f"{_('Place')}: {event.place}")

            if event.description:
                description = event.description.strip()
                if len(description) > 400:
                    description = description[:400] + "..."
                body_parts.append(f"{_('Description')}: {description}")

            body_text = " | ".join(body_parts)
            notify_event_starting(event, body=body_text)
        except Exception as e:
            log.error(f"Notification failed for event {event.id}: {e}")


def _run_command(command_name, *args):
    """Generic command runner with timing and error handling."""
    started_at = time.monotonic()
    try:
        call_command(command_name, *args)
    except Exception as error:
        log.error('Scheduler command failed command=%s error=%s', command_name, error, exc_info=True)
    finally:
        log.info('Scheduler command finished command=%s duration=%.3fs wal_size=%s', command_name, time.monotonic() - started_at, wal_size())


def run_send_email_digest():
    """Execute send_email_digest management command"""
    with _db_lock:
        _run_command('send_email_digest')


def run_chat_rooms():
    """Execute chat_rooms management command"""
    with _db_lock:
        _run_command('chat_rooms')


def run_vote():
    """Execute vote management command"""
    with _db_lock:
        _run_command('vote')


def run_count_citizens():
    """Execute count_citizens management command"""
    with _db_lock:
        _run_command('count_citizens')


def run_delete_archived_posts():
    """Execute delete_archived_posts management command"""
    with _db_lock:
        _run_command('delete_archived_posts')


def run_process_payment_reminders():
    with _db_lock:
        _run_command('process_payment_reminders')


def run_analyze_transcription():
    _run_command('analyze_transcription')


def run_update_site():
    """Execute update_site management command"""
    with _db_lock:
        _run_command('update_site')


def run_import_localities():
    """Download fresh GeoNames dumps and refresh the locality catalog."""
    with _db_lock:
        _run_command('import_localities', '--download')


def run_import_localities_if_catalog_empty():
    """Bootstrap the catalog on fresh databases without waiting for the monthly run."""
    from obywatele.models import Locality

    try:
        catalog_empty = not Locality.objects.exists()
    except Exception as error:
        log.error('Locality catalog bootstrap check failed error=%s', error, exc_info=True)
        return
    if not catalog_empty:
        log.info('Locality catalog already populated - skipping bootstrap import')
        return
    log.info('Locality catalog is empty - running bootstrap import')
    run_import_localities()
