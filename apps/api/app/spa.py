"""
Serve the built Angular app (frontend/, `npm run build`) at the site root: config/urls.py sends here every path
no Django page, API, admin or public link claims (its last pattern).

The build lives in frontend/dist/zyenos-app/browser and is committed (the server runs no npm). Files with a hash in
their name are cached for a year; any other path (a deep link such as /dashboard) gets index.html, so Angular's router
takes over. A path without its slash that is a Django page not in the app (/jobs) goes on to it (/jobs/), as
Django's APPEND_SLASH did before the app took the root.

Signed-out visitors may open the build's files and the account pages (PUBLIC: sign in, password reset, signed out);
any other page sends them to /login?next=<that page> and back after signing in. A signed-in visitor opening /login
goes straight on to `next`.

The app was served under /app/ before: legacy() moves those addresses to the same page at the root, and answers the
old service worker's update check with Angular's safety worker, which removes it from installed browsers.
"""

import json
import mimetypes
import re
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect
from django.urls import Resolver404, resolve
from django.views.decorators.http import require_GET

DIST = Path(getattr(settings, 'FRONTEND_DIST', settings.BASE_DIR / 'frontend' / 'dist' / 'zyenos-app' / 'browser'))
YEAR = 60 * 60 * 24 * 365
# The Angular routes that open without a session (app.routes.ts, the `public` group).
# Build files whose name carries a content hash (main-OMHYWGQK.js, chunk-BRfHxb-H.js): cached for a year. Anything
# else, notably the service worker (ngsw-worker.js, ngsw.json), the manifest and the icons, is revalidated each time,
# so a new build reaches installed apps.
HASHED = re.compile(r'-[A-Za-z0-9_-]{8}$')
UNHASHED = ('ngsw', 'safety-worker', 'worker-basic')
mimetypes.add_type('application/manifest+json', '.webmanifest')
PUBLIC = re.compile(r'^(login|signed-out|password-reset(/sent)?|reset/complete|reset/[^/]+/[^/]+)/?$')


@require_GET
def asset(request, path):
    """A file of the build (main-ABC123.js, styles-…css, fonts, favicon, manifest, icons, service worker). 404 if it
    isn't one. Signed-out visitors get these too: the browser fetches the manifest and the worker without a session."""
    file = (DIST / path).resolve()
    if DIST.resolve() not in file.parents or not file.is_file():
        raise Http404
    response = FileResponse(open(file, 'rb'), content_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
    hashed = (bool(HASHED.search(file.stem)) and not file.stem.startswith(UNHASHED)
              and file.suffix in ('.js', '.css', '.woff2', '.woff', '.svg', '.png'))
    response['Cache-Control'] = f'public, max-age={YEAR}, immutable' if hashed else 'no-cache'
    return response


def manifest(file: Path) -> HttpResponse:
    """The web app manifest (installing the app) under the site's own name from Django admin > Site information.
    Not in the service worker's cache (ngsw-config.json), which would refuse a file that differs from the build."""
    from apps.core.siteinfo.services import get_site_info
    data = json.loads(file.read_text(encoding='utf-8'))
    name = get_site_info().site_name or data.get('name')
    data['name'] = data['short_name'] = name
    response = HttpResponse(json.dumps(data, indent=2), content_type='application/manifest+json')
    response['Cache-Control'] = 'no-cache'
    return response


@require_GET
def index(request, path=''):
    if path == 'manifest.webmanifest' and (DIST / path).is_file():
        return manifest(DIST / path)
    if path and (DIST / path).is_file():
        return asset(request, path)
    django_page = _django_page(path)
    if django_page:
        return HttpResponseRedirect(django_page + ('?' + request.META['QUERY_STRING'] if request.META.get('QUERY_STRING') else ''))
    public = bool(PUBLIC.match(path))
    if not request.user.is_authenticated and not public:
        target = request.get_full_path()
        return HttpResponseRedirect('/login' + ('?' + urlencode({'next': target}) if target.rstrip('/') else ''))
    if request.user.is_authenticated and path.rstrip('/') == 'login':
        from apps.api.app.auth import safe_next
        return HttpResponseRedirect(safe_next(request, request.GET.get('next')))
    index_file = DIST / 'index.html'
    if not index_file.is_file():
        return HttpResponse('The Angular app is not built yet: run `npm run build` in frontend/.', status=503,
                            content_type='text/plain')
    response = HttpResponse(index_file.read_bytes(), content_type='text/html; charset=utf-8')
    response['Cache-Control'] = 'no-cache'   # always the newest build; its hashed files are cached
    return response


def _django_page(path: str) -> str | None:
    """Where a path without its slash goes when it names a Django page and the app has no page of its own there:
    'jobs' -> '/jobs/' (the Django page), 'analytics' -> '/dashboard' (the app's version of that page). Else None."""
    if not path or path.endswith('/') or '.' in path.rsplit('/', 1)[-1]:
        return None
    from apps.api.app.middleware import angular_url
    try:
        match = resolve('/' + path + '/')
    except Resolver404:
        return None
    if match.url_name in ('spa-path', 'spa-legacy'):
        return None
    target = angular_url('/' + path + '/') or '/' + path + '/'
    return None if target.split('?')[0] == '/' + path else target


@require_GET
def legacy(request, path=None):
    """/app/<path> (the app's old address) -> /<path>, the query kept. The old service worker (registered for /app/)
    asks for /app/ngsw-worker.js to update itself: it gets the safety worker, which unregisters it."""
    path = path or ''
    if path == 'ngsw-worker.js' and (DIST / 'safety-worker.js').is_file():
        response = FileResponse(open(DIST / 'safety-worker.js', 'rb'), content_type='application/javascript')
        response['Cache-Control'] = 'no-cache'
        return response
    if path == 'ngsw.json':
        raise Http404   # the old worker finds no manifest and stops serving its cached copy
    query = request.META.get('QUERY_STRING')
    return HttpResponseRedirect('/' + path + ('?' + query if query else ''))
