"""Import the locality catalog from local GeoNames dump files.

The import reads only local files in the data directory; no external provider
is contacted while importing unless ``--download`` is given, and never while
serving forms. See docs/LOCALITY_CATALOG.md for the operating procedure.

Data source: GeoNames (https://www.geonames.org), licensed CC-BY 4.0.
"""

import io
import zipfile
from pathlib import Path
from urllib.request import urlopen

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from obywatele.localities import import_geonames_data

DUMP_BASE_URL = 'https://download.geonames.org/export/dump'


def default_data_dir():
    return Path(settings.BASE_DIR) / 'data' / 'geonames'


def _download(url, target):
    with urlopen(url, timeout=120) as response:
        target.write_bytes(response.read())


class Command(BaseCommand):
    help = 'Import localities from GeoNames dump files in the data directory.'

    def add_arguments(self, parser):
        parser.add_argument('--data-dir', default='', help='Directory with GeoNames files (default: data/geonames).')
        parser.add_argument('--download', action='store_true', help='Download the worldwide baseline, admin division files and full country dumps before importing.')
        parser.add_argument('--countries', default='PL', help='Comma-separated country codes for full-depth dumps used with --download (default: PL).')

    def handle(self, *args, **options):
        data_dir = Path(options['data_dir']) if options['data_dir'] else default_data_dir()
        data_dir.mkdir(parents=True, exist_ok=True)

        if options['download']:
            countries = [code.strip().upper() for code in options['countries'].split(',') if code.strip()]
            for code in countries:
                if len(code) != 2 or not code.isalpha():
                    raise CommandError(f'Invalid country code: {code!r}')
            downloads = [(f'{DUMP_BASE_URL}/cities500.zip', 'cities500'), (f'{DUMP_BASE_URL}/admin1CodesASCII.txt', None), (f'{DUMP_BASE_URL}/admin2Codes.txt', None), (f'{DUMP_BASE_URL}/countryInfo.txt', None)]
            downloads.extend((f'{DUMP_BASE_URL}/{code}.zip', code) for code in countries)
            downloads.extend((f'{DUMP_BASE_URL}/alternatenames/{code}.zip', f'alternatenames/{code}') for code in countries)
            for url, extract in downloads:
                name = url.rsplit('/', 1)[-1]
                self.stdout.write(f'Downloading {name}…')
                if extract:
                    with urlopen(url, timeout=300) as response:
                        archive = zipfile.ZipFile(io.BytesIO(response.read()))
                    for member in archive.namelist():
                        if member == f'{extract.rsplit("/", 1)[-1]}.txt':
                            target = data_dir / 'alternatenames' / member if '/' in extract else data_dir / member
                            target.parent.mkdir(parents=True, exist_ok=True)
                            target.write_bytes(archive.read(member))
                else:
                    _download(url, data_dir / name)
                self.stdout.write(f'{name}: done')

        present = sorted(path.name for path in data_dir.glob('*.txt'))
        if not present:
            raise CommandError(f'No GeoNames .txt files found in {data_dir}. Use --download or place the files there manually.')
        self.stdout.write(f'Importing from {data_dir}: {", ".join(present)}')
        stats = import_geonames_data(data_dir, log=self.stdout.write)
        self.stdout.write(
            self.style.SUCCESS(
                f'Import finished in {stats["seconds"]}s: {stats["processed"]} rows processed, '
                f'{stats["skipped_country"]} skipped (unknown country), {stats["deactivated"]} deactivated, '
                f'{stats["total"]} localities in catalog'
            )
        )
