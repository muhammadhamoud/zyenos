from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.test import RequestFactory

from apps.usermanagement.users.emails import send_welcome_email


class Command(BaseCommand):
    help = 'Send the welcome e-mail (real design) to check the e-mail settings in .env. Never prints the password.'

    def add_arguments(self, parser):
        parser.add_argument('--to', help='Recipient (default: EMAIL_HOST_USER, the sending account).')
        parser.add_argument('--user', help='Whose details to show in the e-mail (default: the superuser).')
        parser.add_argument('--base-url', default='http://localhost:8000', help='Portal address used in the links.')

    def handle(self, *args, **options):
        to = options['to'] or settings.EMAIL_HOST_USER
        if not to:
            raise CommandError('No recipient: pass --to or set EMAIL_HOST_USER in .env.')
        User = get_user_model()
        user = User.objects.filter(email=options['user']).first() if options['user'] else User.objects.filter(is_superuser=True).first()
        if user is None:
            raise CommandError('User not found.')

        self.stdout.write(f'Backend:  {settings.EMAIL_BACKEND}')
        self.stdout.write(f'Server:   {settings.EMAIL_HOST}:{settings.EMAIL_PORT}  TLS={settings.EMAIL_USE_TLS}  SSL={getattr(settings, "EMAIL_USE_SSL", False)}')
        self.stdout.write(f'Login:    {settings.EMAIL_HOST_USER or "(none)"}  password {"set" if settings.EMAIL_HOST_PASSWORD else "NOT set"}')
        self.stdout.write(f'From:     {settings.DEFAULT_FROM_EMAIL}')
        self.stdout.write(f'To:       {to}  (details of {user.email})')

        url = urlsplit(options['base_url'])
        request = RequestFactory().get('/', secure=url.scheme == 'https', HTTP_HOST=url.netloc)
        try:
            send_welcome_email(user, request, to=to, fail_silently=False)
        except Exception as error:
            raise CommandError(f'Sending failed: {type(error).__name__}: {error}')
        self.stdout.write(self.style.SUCCESS('Sent.' if 'smtp' in settings.EMAIL_BACKEND else 'Sent to the console backend (printed above), not a real mailbox.'))
