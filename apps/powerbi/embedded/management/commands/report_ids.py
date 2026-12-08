"""
Power BI ids of the report catalog from Excel (the same as Reports & groups > Power BI ids from Excel).

    python manage.py report_ids --export reports_ids.xlsx               the sheet: one row per report, by slug
    python manage.py report_ids --import reports_ids.xlsx               dry run: what loading would change
    python manage.py report_ids --import reports_ids.xlsx --commit      save
    python manage.py report_ids --import reports_ids.xlsx --overwrite --commit   also replace ids already stored

Rules: apps/powerbi/embedded/ids_workbook.py (empty cells keep, all or nothing).
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.powerbi.embedded.ids_workbook import IdsFileError, build_workbook, load_ids_file


class Command(BaseCommand):
    help = 'Export or import the Power BI ids of the report catalog (.xlsx or .csv); the import is a dry run unless --commit.'

    def add_arguments(self, parser):
        parser.add_argument('--export', metavar='FILE', help='Write the sheet to this .xlsx file.')
        parser.add_argument('--import', dest='import_file', metavar='FILE', help='Read ids from this .xlsx or .csv file.')
        parser.add_argument('--overwrite', action='store_true', help='Replace ids already stored (default: keep them).')
        parser.add_argument('--commit', action='store_true', help='Save the import (default: dry run).')

    def handle(self, *args, export=None, import_file=None, overwrite=False, commit=False, **options):
        if bool(export) == bool(import_file):
            raise CommandError('Give --export FILE or --import FILE.')
        if export:
            Path(export).write_bytes(build_workbook())
            self.stdout.write(self.style.SUCCESS(f'Written: {export}'))
            return
        path = Path(import_file)
        if not path.exists():
            raise CommandError(f'No file {path}.')
        with path.open('rb') as fh:
            try:
                rep = load_ids_file(fh, check_only=not commit, overwrite=overwrite)
            except IdsFileError as exc:
                raise CommandError(str(exc))
        for line in rep.lines:
            self.stdout.write(f'  ~ {line}')
        for line in rep.kept:
            self.stdout.write(f'  = {line}')
        for line in rep.warnings:
            self.stdout.write(self.style.WARNING(f'  ! {line}'))
        for line in rep.errors:
            self.stdout.write(self.style.ERROR(f'  x {line}'))
        summary = f'{rep.updated} to update, {rep.unchanged} unchanged, {len(rep.kept)} kept'
        if rep.errors:
            raise CommandError(f'{len(rep.errors)} problem(s): nothing saved. ({summary})')
        if rep.saved:
            self.stdout.write(self.style.SUCCESS(f'Saved: {summary}.'))
        else:
            self.stdout.write(f'Dry run: {summary}. Add --commit to save.')
