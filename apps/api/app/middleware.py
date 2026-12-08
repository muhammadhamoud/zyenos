"""
The Angular app is the front end: a browser opening a Django page that has an Angular version is redirected to it,
e.g. /analytics/ -> /dashboard, /exchange/12/?year=2027 -> /exchange/12?year=2027 (the pages are in
navigation.ANGULAR_ROUTES). The Django templates stay as the backup:

- settings.ANGULAR_FRONTEND = False (.env ANGULAR_FRONTEND=False) turns the redirects off for everyone;
- ?classic=1 on any page turns them off for your session (the Django pages again), ?classic=0 turns them back on.

The app is served at the site root (apps/api/app/spa.py): its routes have no trailing slash, the Django pages do, so
/exchange/12/ is the Django page and /exchange/12 the app's. Only page views are redirected: GET/HEAD, not htmx
requests, not /api/, /admin/, /static/ or /media/, not the app's own paths. Form posts, downloads and the pages not
ported yet (their own URL names) stay on Django.
"""

from django.conf import settings
from django.http import HttpResponseRedirect
from django.urls import Resolver404, resolve

from apps.api.app.navigation import ANGULAR_ROUTES

CLASSIC_SESSION_KEY = 'classic_pages'
SKIP = ('/api/', '/admin/', '/static/', '/media/', '/__')


def angular_url(path: str, query: str = '') -> str | None:
    """'/<route>[?query]' for a Django page path that has an Angular page, else None."""
    try:
        match = resolve(path)
    except Resolver404:
        return None
    if match.url_name in ('spa', 'spa-path', 'spa-legacy', 'root'):
        return None   # already the app (or its old address, which moves on by itself)
    route = ANGULAR_ROUTES.get(match.view_name)
    if not route:
        return None
    try:
        route = route.format(**match.kwargs)
    except (KeyError, IndexError):
        return None
    return route + (f'?{query}' if query else '')


class AngularRedirectMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, 'ANGULAR_FRONTEND', True) and request.method in ('GET', 'HEAD') \
                and not request.path_info.startswith(SKIP) and not request.headers.get('HX-Request'):
            session = getattr(request, 'session', None)
            classic = request.GET.get('classic')
            if session is not None and classic in ('0', '1'):
                session[CLASSIC_SESSION_KEY] = classic == '1'
            if not (session is not None and session.get(CLASSIC_SESSION_KEY)):
                query = request.GET.copy()
                query.pop('classic', None)
                url = angular_url(request.path_info, query.urlencode())
                if url:
                    return HttpResponseRedirect(url)
        return self.get_response(request)
