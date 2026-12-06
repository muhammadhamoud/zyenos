"""
The Angular app is the front end: a browser opening a Django page that has an Angular version is redirected to it,
e.g. /dashboard/ -> /app/dashboard, /exchange/12/?year=2027 -> /app/exchange/12?year=2027 (the pages are in
navigation.ANGULAR_ROUTES). The Django templates stay as the backup:

- settings.ANGULAR_FRONTEND = False (.env ANGULAR_FRONTEND=False) turns the redirects off for everyone;
- ?classic=1 on any page turns them off for your session (the Django pages again), ?classic=0 turns them back on.

Only page views are redirected: GET/HEAD, not htmx requests, not /app/, /api/, /admin/, /static/ or /media/. Form
posts, downloads and the pages not ported yet (their own URL names) stay on Django.
"""

from django.conf import settings
from django.http import HttpResponseRedirect
from django.urls import Resolver404, resolve

from apps.api.app.navigation import ANGULAR_ROUTES

CLASSIC_SESSION_KEY = 'classic_pages'
SKIP = ('/app/', '/api/', '/admin/', '/static/', '/media/', '/__')
STATIC_ROUTES = {r for r in ANGULAR_ROUTES.values() if '{' not in r}


def angular_url(path: str, query: str = '') -> str | None:
    """'/app/<route>[?query]' for a Django page path that has an Angular page, else None."""
    try:
        match = resolve(path)
    except Resolver404:
        # Not a Django page, but the path of an Angular one (e.g. /dashboard/, /exchange): open that.
        short = '/' + path.strip('/')
        return '/app' + short + (f'?{query}' if query else '') if short in STATIC_ROUTES else None
    route = ANGULAR_ROUTES.get(match.view_name)
    if not route:
        return None
    try:
        route = route.format(**match.kwargs)
    except (KeyError, IndexError):
        return None
    return '/app' + route + (f'?{query}' if query else '')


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
