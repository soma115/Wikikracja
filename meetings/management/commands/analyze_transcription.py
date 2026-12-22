from datetime import date

from django.core.management.base import BaseCommand, CommandError

from meetings.services.transcription_analysis import analyze_transcription


class Command(BaseCommand):
    help = 'Smooth and analyze the latest meeting transcript with NVIDIA, storing the result in the transcript document'

    def add_arguments(self, parser):
        parser.add_argument('--date', help='Analyze the transcript for a specific date (YYYY-MM-DD) instead of the latest one')
        parser.add_argument('--force', action='store_true', help='Replace an existing analysis section')

    def handle(self, *args, **options):
        day = None
        if options.get('date'):
            try:
                day = date.fromisoformat(options['date'])
            except ValueError as error:
                raise CommandError('--date must use the YYYY-MM-DD format') from error

        result = analyze_transcription(day, force=options['force'])
        post_label = f' post={result.post_id}' if result.post_id is not None else ''
        self.stdout.write(f'Transcription analysis status={result.status}{post_label}')
