from django.core.management.base import BaseCommand

from apps.usermanagement.profiles.job_titles import DEFAULT_JOB_TITLES
from apps.usermanagement.profiles.models import JobTitle


def seed_job_titles(model=JobTitle) -> int:
    """Insert missing default titles; existing rows (and your own titles) are left alone."""
    existing = set(model.objects.values_list('name', flat=True))
    new = [
        model(name=name, department=department, sort_order=index)
        for department, names in DEFAULT_JOB_TITLES.items()
        for index, name in enumerate(names)
        if name not in existing
    ]
    model.objects.bulk_create(new)
    return len(new)


class Command(BaseCommand):
    help = 'Seed default hotel and restaurant job titles (adds missing ones only).'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS(f'{seed_job_titles()} job titles added.'))
