"""Record the pages signed-in users open (apps.usage.models.PageView).

Only full pages count: GET, status 200, HTML, no file download, not a background (fetch / XHR / frame) request,
and not static files, media, the API, the admin or the Angular app (served at the root: its pages are recorded
by POST /api/app/usage/view/ as the router opens them, apps.usage.services.record_app_view). USAGE_TRACKING=False switches it off. Never breaks the page.
"""
import logging
import time

from django.conf import settings

log = logging.getLogger(__name__)
SKIP_PREFIXES = ('/static/', '/media/', '/api/', '/admin/', '/app/', '/__reload__/', '/favicon')
SPA_VIEWS = ('spa', 'spa-path', 'spa-legacy', 'root')   # config/urls.py: the Angular app's index page


class PageViewMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.enabled = getattr(settings, 'USAGE_TRACKING', True)

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        if self.enabled and counts(request, response):
            try:
                from .models import PageView
                match = request.resolver_match
                PageView.objects.create(user=request.user, path=request.path[:300],
                                        view_name=(match.view_name if match else '')[:120],
                                        duration_ms=min(int((time.monotonic() - start) * 1000), 2_000_000_000))
            except Exception:
                log.exception('usage: page view not recorded')
        return response


def counts(request, response) -> bool:
    if request.method != 'GET' or response.status_code != 200:
        return False
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated or request.path.startswith(SKIP_PREFIXES):
        return False
    match = getattr(request, 'resolver_match', None)
    if match and match.url_name in SPA_VIEWS:
        return False
    h = request.headers
    if h.get('X-Requested-With') or h.get('HX-Request') or h.get('Sec-Fetch-Dest') in ('empty', 'iframe'):
        return False
    return (response.get('Content-Type') or '').startswith('text/html') and not response.get('Content-Disposition')
