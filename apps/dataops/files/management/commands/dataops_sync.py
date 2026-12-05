from django.core.management.base import BaseCommand

from apps.dataops.files.events import sync


class Command(BaseCommand):
    help = ('Close reload requests whose day has been loaded and mark files sent from the portal as loaded, '
            'notifying the people who asked. Run after the scheduled loader.')

    def handle(self, *args, **options):
        result = sync()
        self.stdout.write(f"{result['requests_closed']} request(s) closed, {result['uploads_loaded']} upload(s) loaded")
