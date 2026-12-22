import os
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase as DjangoTestCase
from django.utils import timezone

from events.models import Event
from zzz.scheduler import (
    _acquire_scheduler_lock,
    _get_locality_import_stagger,
    _get_staggered_minute_fields,
    _run_command,
    _start_scheduler,
    run_analyze_transcription,
    run_delete_archived_posts,
    run_import_localities,
    run_import_localities_if_catalog_empty,
    run_meeting_notification,
    should_start_scheduler,
)


class MeetingNotificationTest(DjangoTestCase):
    def test_notifies_when_recurring_occurrence_starts(self):
        current = timezone.make_aware(datetime(2026, 1, 8, 10, 15, 30))
        event = Event.objects.create(title='Weekly meeting', start_date=timezone.make_aware(datetime(2026, 1, 1, 10, 15)), frequency='weekly')

        with patch('django.utils.timezone.now', return_value=current), patch('events.services.notify_event_starting') as notify:
            run_meeting_notification()

        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[0].pk, event.pk)
        self.assertIn('10:15', notify.call_args.kwargs['body'])

    def test_notifies_clamped_monthly_occurrence(self):
        current = timezone.make_aware(datetime(2026, 2, 28, 10, 15, 30))
        event = Event.objects.create(title='Month-end meeting', start_date=timezone.make_aware(datetime(2026, 1, 31, 10, 15)), frequency='monthly')

        with patch('django.utils.timezone.now', return_value=current), patch('events.services.notify_event_starting') as notify:
            run_meeting_notification()

        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[0].pk, event.pk)
        self.assertIn('10:15', notify.call_args.kwargs['body'])

    def test_notifies_weekly_event_at_local_time_after_dst_ends(self):
        event = Event.objects.create(title='Weekly DST meeting', start_date=timezone.make_aware(datetime(2026, 4, 15, 21)), frequency='weekly')
        current = timezone.make_aware(datetime(2026, 11, 4, 21, 0, 30))

        with patch('django.utils.timezone.now', return_value=current), patch('events.services.notify_event_starting') as notify:
            run_meeting_notification()

        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[0].pk, event.pk)
        self.assertIn('21:00', notify.call_args.kwargs['body'])


class SchedulerStartGuardTest(TestCase):
    def test_heavy_jobs_run_every_ten_minutes_with_instance_offsets(self):
        scheduler = MagicMock()
        with (
            patch.dict(os.environ, {'SCHEDULER_INSTANCE': 'instance-6'}),
            patch('zzz.scheduler._acquire_scheduler_lock', return_value=object()),
            patch('zzz.scheduler.BackgroundScheduler', return_value=scheduler),
            patch('zzz.scheduler._scheduler_lock_fd', None),
        ):
            _start_scheduler()

        triggers = {call.kwargs['id']: call.kwargs['trigger'] for call in scheduler.add_job.call_args_list if call.kwargs.get('id') in {'chat_rooms', 'count_citizens', 'meeting_notification'}}
        now = timezone.make_aware(datetime(2026, 1, 8, 9, 1))

        count_first = triggers['count_citizens'].get_next_fire_time(None, now)
        count_second = triggers['count_citizens'].get_next_fire_time(count_first, count_first)
        chat_first = triggers['chat_rooms'].get_next_fire_time(None, now)
        chat_second = triggers['chat_rooms'].get_next_fire_time(chat_first, chat_first)
        meeting_first = triggers['meeting_notification'].get_next_fire_time(None, now)

        self.assertEqual(_get_staggered_minute_fields('instance-6'), {'count_citizens': '5,15,25,35,45,55', 'chat_rooms': '0,10,20,30,40,50'})
        self.assertEqual((count_first.minute, count_second.minute), (5, 15))
        self.assertEqual((chat_first.minute, chat_second.minute), (10, 20))
        self.assertEqual(meeting_first.minute, 1)

    def test_schedules_archived_document_cleanup(self):
        scheduler = MagicMock()
        with patch('zzz.scheduler._acquire_scheduler_lock', return_value=object()), patch('zzz.scheduler.BackgroundScheduler', return_value=scheduler), patch('zzz.scheduler._scheduler_lock_fd', None):
            _start_scheduler()

        cleanup_jobs = [job for job in scheduler.add_job.call_args_list if job.kwargs.get('id') == 'delete_archived_posts']
        self.assertEqual(len(cleanup_jobs), 1)
        self.assertIs(cleanup_jobs[0].args[0], run_delete_archived_posts)

    def test_schedules_transcription_analysis_at_four_in_the_morning(self):
        scheduler = MagicMock()
        with patch('zzz.scheduler._acquire_scheduler_lock', return_value=object()), patch('zzz.scheduler.BackgroundScheduler', return_value=scheduler), patch('zzz.scheduler._scheduler_lock_fd', None):
            _start_scheduler()

        analysis_jobs = [job for job in scheduler.add_job.call_args_list if job.kwargs.get('id') == 'analyze_transcription']
        self.assertEqual(len(analysis_jobs), 1)
        self.assertIs(analysis_jobs[0].args[0], run_analyze_transcription)
        now = timezone.make_aware(datetime(2026, 1, 8, 3, 59))
        run_time = analysis_jobs[0].kwargs['trigger'].get_next_fire_time(None, now)
        self.assertEqual((run_time.hour, run_time.minute), (4, 0))

    def test_schedules_digest_after_daily_processing(self):
        scheduler = MagicMock()
        with patch('zzz.scheduler._acquire_scheduler_lock', return_value=object()), patch('zzz.scheduler.BackgroundScheduler', return_value=scheduler), patch('zzz.scheduler._scheduler_lock_fd', None):
            _start_scheduler()

        now = timezone.make_aware(datetime(2026, 1, 8, 7, 59))
        run_times = {
            call.kwargs['id']: call.kwargs['trigger'].get_next_fire_time(None, now)
            for call in scheduler.add_job.call_args_list
            if call.kwargs.get('id') in {'vote', 'delete_archived_posts', 'process_payment_reminders', 'send_email_digest'}
        }

        self.assertEqual((run_times['vote'].hour, run_times['vote'].minute), (8, 5))
        self.assertEqual((run_times['delete_archived_posts'].hour, run_times['delete_archived_posts'].minute), (8, 10))
        self.assertEqual((run_times['process_payment_reminders'].hour, run_times['process_payment_reminders'].minute), (8, 15))
        self.assertEqual((run_times['send_email_digest'].hour, run_times['send_email_digest'].minute), (8, 30))

    def test_schedules_monthly_locality_import_on_first_night_staggered_by_instance(self):
        scheduler = MagicMock()
        with (
            patch.dict(os.environ, {'SCHEDULER_INSTANCE': 'instance-3'}),
            patch('zzz.scheduler._acquire_scheduler_lock', return_value=object()),
            patch('zzz.scheduler.BackgroundScheduler', return_value=scheduler),
            patch('zzz.scheduler._scheduler_lock_fd', None),
        ):
            _start_scheduler()

        import_jobs = [job for job in scheduler.add_job.call_args_list if job.kwargs.get('id') == 'import_localities']
        self.assertEqual(len(import_jobs), 1)
        self.assertIs(import_jobs[0].args[0], run_import_localities)
        now = timezone.make_aware(datetime(2026, 1, 8, 10, 0))
        run_time = import_jobs[0].kwargs['trigger'].get_next_fire_time(None, now)
        self.assertEqual(run_time.day, 1)
        self.assertEqual((run_time.hour, run_time.minute), (3, 14))

    def test_locality_import_stagger_spreads_instances_without_overlap(self):
        slots = {_get_locality_import_stagger(f'instance-{number}')['hour'] * 60 + _get_locality_import_stagger(f'instance-{number}')['minute'] for number in range(1, 15)}
        self.assertEqual(len(slots), 14)
        first = _get_locality_import_stagger('instance-1')
        self.assertEqual((first['hour'], first['minute']), (3, 0))
        last = _get_locality_import_stagger('instance-14')
        self.assertEqual((last['hour'], last['minute']), (4, 31))

    def test_schedules_locality_catalog_bootstrap_as_one_off_job(self):
        scheduler = MagicMock()
        with patch('zzz.scheduler._acquire_scheduler_lock', return_value=object()), patch('zzz.scheduler.BackgroundScheduler', return_value=scheduler), patch('zzz.scheduler._scheduler_lock_fd', None):
            _start_scheduler()

        bootstrap_jobs = [job for job in scheduler.add_job.call_args_list if job.kwargs.get('id') == 'import_localities_bootstrap']
        self.assertEqual(len(bootstrap_jobs), 1)
        self.assertIs(bootstrap_jobs[0].args[0], run_import_localities_if_catalog_empty)
        self.assertIn('run_date', bootstrap_jobs[0].kwargs)

    def test_management_commands_do_not_start_scheduler(self):
        with patch.dict(os.environ, {'SCHEDULER_ENABLED': 'true', 'RUN_MAIN': 'false'}), patch('zzz.scheduler.sys.argv', ['manage.py', 'migrate']):
            self.assertFalse(should_start_scheduler())

    def test_dedicated_command_starts_scheduler(self):
        with patch.dict(os.environ, {'SCHEDULER_ENABLED': 'true', 'RUN_MAIN': 'false'}), patch('zzz.scheduler.sys.argv', ['manage.py', 'run_scheduler']):
            self.assertTrue(should_start_scheduler())

    def test_help_command_does_not_start_scheduler(self):
        with patch.dict(os.environ, {'SCHEDULER_ENABLED': 'true', 'RUN_MAIN': 'false'}), patch('zzz.scheduler.sys.argv', ['manage.py', 'help', 'run_scheduler']):
            self.assertFalse(should_start_scheduler())

    def test_http_process_stays_disabled(self):
        with patch.dict(os.environ, {'SCHEDULER_ENABLED': 'false', 'RUN_MAIN': 'false'}), patch('zzz.scheduler.sys.argv', ['daphne', 'zzz.routing:application']):
            self.assertFalse(should_start_scheduler())


class SchedulerStartupLoggingTest(TestCase):
    def test_start_logs_lock_and_process_identity(self):
        scheduler = MagicMock()
        with (
            patch.dict(os.environ, {'SCHEDULER_INSTANCE': 'instance-2', 'SCHEDULER_LOCK_FILE': '/tmp/instance-2-scheduler.lock'}),
            patch('zzz.scheduler.sys.argv', ['manage.py', 'run_scheduler']),
            patch('zzz.scheduler._acquire_scheduler_lock', return_value=object()),
            patch('zzz.scheduler.BackgroundScheduler', return_value=scheduler),
            patch('zzz.scheduler._scheduler_lock_fd', None),
            self.assertLogs('zzz.scheduler', level='INFO') as logs,
        ):
            _start_scheduler()

        self.assertTrue(any('Acquired scheduler lock path=/tmp/instance-2-scheduler.lock instance=instance-2 pid=' in message for message in logs.output))
        self.assertTrue(any('APScheduler started successfully instance=instance-2 pid=' in message and ' command=run_scheduler' in message for message in logs.output))

    def test_lock_skip_logs_path_instance_and_process_identity(self):
        with (
            patch.dict(os.environ, {'SCHEDULER_INSTANCE': 'instance-4', 'SCHEDULER_LOCK_FILE': '/tmp/instance-4-scheduler.lock'}),
            patch('zzz.scheduler._acquire_scheduler_lock', return_value=None),
            self.assertLogs('zzz.scheduler', level='INFO') as logs,
        ):
            self.assertIsNone(_start_scheduler())

        self.assertTrue(any('skipping initialization path=/tmp/instance-4-scheduler.lock instance=instance-4 pid=' in message for message in logs.output))


class RunSchedulerCommandTest(TestCase):
    def test_requires_scheduler_enabled_before_update_site(self):
        with (
            patch('zzz.management.commands.run_scheduler.should_start_scheduler', return_value=False),
            patch('zzz.management.commands.run_scheduler.call_command') as inner_call_command,
            self.assertRaisesRegex(CommandError, 'run_scheduler requires SCHEDULER_ENABLED=true'),
        ):
            call_command('run_scheduler')

        inner_call_command.assert_not_called()

    def test_reports_lock_failure_when_scheduler_does_not_start(self):
        with (
            patch('zzz.management.commands.run_scheduler.should_start_scheduler', return_value=True),
            patch('zzz.management.commands.run_scheduler.call_command'),
            patch('zzz.management.commands.run_scheduler.start_scheduler', return_value=None),
            self.assertRaisesRegex(CommandError, 'the lock is already held or unavailable'),
        ):
            call_command('run_scheduler')

    def test_stops_scheduler_on_keyboard_interrupt(self):
        scheduler = MagicMock()
        with (
            patch('zzz.management.commands.run_scheduler.should_start_scheduler', return_value=True),
            patch('zzz.management.commands.run_scheduler.call_command'),
            patch('zzz.management.commands.run_scheduler.start_scheduler', return_value=scheduler),
            patch('zzz.management.commands.run_scheduler.stop_scheduler') as stop_scheduler,
            patch('zzz.management.commands.run_scheduler.time.sleep', side_effect=KeyboardInterrupt),
        ):
            call_command('run_scheduler')

        stop_scheduler.assert_called_once_with()


class SchedulerCommandMonitoringTest(TestCase):
    def test_runs_transcription_analysis_command_without_blocking_database_lock(self):
        with patch('zzz.scheduler._db_lock') as db_lock, patch('zzz.scheduler._run_command') as run_command:
            run_analyze_transcription()

        run_command.assert_called_once_with('analyze_transcription')
        db_lock.__enter__.assert_not_called()

    def test_runs_archived_document_cleanup_command_under_database_lock(self):
        with patch('zzz.scheduler._db_lock'), patch('zzz.scheduler._run_command') as run_command:
            run_delete_archived_posts()

        run_command.assert_called_once_with('delete_archived_posts')

    def test_runs_locality_import_with_download_under_database_lock(self):
        with patch('zzz.scheduler._db_lock') as db_lock, patch('zzz.scheduler._run_command') as run_command:
            run_import_localities()

        run_command.assert_called_once_with('import_localities', '--download')
        db_lock.__enter__.assert_called_once()

    def test_bootstrap_skips_import_when_catalog_is_populated(self):
        with patch('obywatele.models.Locality.objects') as objects, patch('zzz.scheduler.run_import_localities') as import_job:
            objects.exists.return_value = True
            run_import_localities_if_catalog_empty()

        import_job.assert_not_called()

    def test_bootstrap_imports_when_catalog_is_empty(self):
        with patch('obywatele.models.Locality.objects') as objects, patch('zzz.scheduler.run_import_localities') as import_job:
            objects.exists.return_value = False
            run_import_localities_if_catalog_empty()

        import_job.assert_called_once_with()

    def test_bootstrap_tolerates_database_errors(self):
        with patch('obywatele.models.Locality.objects') as objects, patch('zzz.scheduler.run_import_localities') as import_job:
            objects.exists.side_effect = RuntimeError('no such table')
            run_import_localities_if_catalog_empty()

        import_job.assert_not_called()

    def test_command_logs_duration_and_wal_size(self):
        with (
            patch('zzz.scheduler.call_command'),
            patch('zzz.scheduler.wal_size', return_value=4096),
            patch('zzz.scheduler.time.monotonic', side_effect=[10.0, 10.25]),
            self.assertLogs('zzz.scheduler', level='INFO') as logs,
        ):
            _run_command('count_citizens')

        self.assertTrue(any('Scheduler command finished command=count_citizens duration=0.250s wal_size=4096' in message for message in logs.output))

    def test_command_logs_failure_and_still_reports_duration(self):
        with (
            patch('zzz.scheduler.call_command', side_effect=RuntimeError('forced failure')),
            patch('zzz.scheduler.wal_size', return_value=None),
            patch('zzz.scheduler.time.monotonic', side_effect=[20.0, 20.5]),
            self.assertLogs('zzz.scheduler', level='INFO') as logs,
        ):
            _run_command('vote')

        self.assertTrue(any('Scheduler command failed command=vote' in message for message in logs.output))
        self.assertTrue(any('Scheduler command finished command=vote duration=0.500s wal_size=None' in message for message in logs.output))


class SchedulerLockTest(TestCase):
    def test_acquires_lock_file_and_keeps_it_available(self):
        with TemporaryDirectory() as directory:
            lock_path = Path(directory) / 'scheduler.lock'
            lock_fd = _acquire_scheduler_lock(str(lock_path))
            self.assertIsNotNone(lock_fd)
            self.assertTrue(lock_path.exists())
            lock_fd.close()

    def test_returns_none_for_unavailable_lock_path(self):
        with TemporaryDirectory() as directory:
            lock_path = Path(directory) / 'missing' / 'scheduler.lock'
            self.assertIsNone(_acquire_scheduler_lock(str(lock_path)))
