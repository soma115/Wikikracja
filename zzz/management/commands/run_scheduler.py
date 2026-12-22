import logging
import os
import time

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from zzz.scheduler import get_scheduler_lock_path, should_start_scheduler, start_scheduler, stop_scheduler

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Run the Wikikracja APScheduler as a dedicated process.'

    def handle(self, *args, **options):
        if not should_start_scheduler():
            raise CommandError('run_scheduler requires SCHEDULER_ENABLED=true.')

        call_command('update_site')
        scheduler = start_scheduler()
        if scheduler is None:
            raise CommandError(f'Scheduler did not start; the lock is already held or unavailable: {get_scheduler_lock_path()}')

        log.info('Wikikracja scheduler is running instance=%s pid=%s lock=%s', os.getenv('SCHEDULER_INSTANCE', 'instance-1'), os.getpid(), get_scheduler_lock_path())
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            log.info('Stopping Wikikracja scheduler...')
        finally:
            stop_scheduler()
