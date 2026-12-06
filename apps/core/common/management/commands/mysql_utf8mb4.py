"""
MySQL / MariaDB: show (and with --convert, fix) tables that are not utf8mb4. See apps/core/common/charset.py.

    python manage.py mysql_utf8mb4             # what would change
    python manage.py mysql_utf8mb4 --convert   # convert now (also happens before every `migrate`)
"""

from django.core.management.base import BaseCommand
from django.db import DEFAULT_DB_ALIAS, connections

from apps.core.common import charset


class Command(BaseCommand):
    help = 'Make the MySQL/MariaDB portal database and its tables utf8mb4 (--convert).'

    def add_arguments(self, parser):
        parser.add_argument('--convert', action='store_true', help='Convert now.')
        parser.add_argument('--database', default=DEFAULT_DB_ALIAS)

    def handle(self, *args, convert, database, **o):
        if connections[database].vendor != 'mysql':
            self.stdout.write(f'{database} is {connections[database].vendor}, not MySQL/MariaDB: nothing to do.')
            return
        if convert:
            n = charset.convert(database, log=self.stdout.write)
            self.stdout.write(self.style.SUCCESS(f'Done: {n} tables converted.' if n else 'Already utf8mb4.'))
            return
        db_collation, tables = charset.plan(database)
        if db_collation:
            self.stdout.write(f'database default: {db_collation}')
        for table, collation in tables:
            self.stdout.write(f'{table}: {collation}')
        self.stdout.write(f'{len(tables)} tables to convert; run with --convert.' if db_collation or tables
                          else 'Already utf8mb4.')
