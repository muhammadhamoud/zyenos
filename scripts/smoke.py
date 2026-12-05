"""
Smoke test against the configured database: logs in as the first active superuser (or the
user given with --email) and requests every main page. Read-only apart from the session.

    python scripts/smoke.py [--email someone@example.com]
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.dev')

import django  # noqa: E402

django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.test import Client  # noqa: E402
from django.test.utils import setup_test_environment  # noqa: E402

PAGES = [
    '/dashboard/', '/users/', '/profile/', '/notifications/', '/announcements/',
    '/analytics/executive/', '/analytics/occupancy/', '/analytics/revenue/', '/analytics/properties/', '/analytics/goals/', '/analytics/metrics/', '/reports/', '/dataops/', '/dataops/files/', '/dataops/files/?export=csv',
    '/settings/mappings/', '/settings/mappings/rate-codes/details/?unmapped=on', '/settings/mappings/segmentations/details/', '/properties/portfolios/', '/properties/portfolios/new/', '/properties/attributes/', '/properties/attributes/new/', '/properties/profiles/', '/properties/profiles/1/edit/',
    '/api/v1/properties/', '/api/v1/reports/', '/api/v1/settings/', '/api/v1/search/?q=a&limit=abc',
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--email')
    parser.add_argument('pages', nargs='*')
    args = parser.parse_args()

    setup_test_environment()
    User = get_user_model()
    user = User.objects.filter(email=args.email).first() if args.email else User.objects.filter(is_superuser=True, is_active=True).first()
    if user is None:
        sys.exit('No user found.')
    client = Client(SERVER_NAME='localhost')
    anonymous = client.get('/dashboard/')
    print(f'{"anonymous /dashboard/":45} {anonymous.status_code} -> {anonymous.get("Location", "")}')
    client.force_login(user)
    failures = 0
    for page in args.pages or PAGES:
        response = client.get(page)
        ok = response.status_code < 400
        failures += not ok
        print(f'{page:45} {response.status_code}{"" if ok else "  <-- FAIL"}')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
