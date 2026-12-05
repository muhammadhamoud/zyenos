"""Apply the signed-in user's profile preferences (language, timezone) to every request."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.utils import timezone, translation


class UserPreferencesMiddleware:
    """
    Runs after AuthenticationMiddleware. Activates Profile.locale (falls back to LANGUAGE_CODE
    when it isn't one of settings.LANGUAGES) and Profile.timezone (falls back to TIME_ZONE), so
    dates, times, numbers and Django's own messages follow the user's choice on /profile/.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.languages = {code for code, _ in settings.LANGUAGES}

    def __call__(self, request):
        language, zone = None, None
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated:
            profile = getattr(user, 'profile', None)
            if profile is not None:
                if profile.locale in self.languages:
                    language = profile.locale
                try:
                    zone = ZoneInfo(profile.timezone) if profile.timezone else None
                except (ZoneInfoNotFoundError, ValueError):
                    zone = None
        if language:
            translation.activate(language)
            request.LANGUAGE_CODE = language
        if zone:
            timezone.activate(zone)
        try:
            response = self.get_response(request)
        finally:
            if zone:
                timezone.deactivate()
            if language:
                translation.deactivate()
        if language:
            response.headers.setdefault('Content-Language', language)
        return response


class DownloadDoneCookieMiddleware:
    """
    Stamps a `download_done` cookie on every file download (Content-Disposition: attachment).
    A download never loads a new page, so the navbar's top loader (started on `beforeunload`)
    would never stop: the navbar script watches this cookie and stops the loader when it changes.
    """

    COOKIE = 'download_done'

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.headers.get('Content-Disposition', '').lower().startswith('attachment'):
            import time
            response.set_cookie(self.COOKIE, str(time.time_ns()), max_age=300, samesite='Lax', httponly=False)
        return response
