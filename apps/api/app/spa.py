"""
Serve the built Angular app (frontend/, `npm run build`) at /app/.

The build lives in frontend/dist/zyenos-app/browser and is committed (the server runs no npm). Files with a hash in
their name are cached for a year; everything else under /app/ (a deep link such as /app/dashboard) gets index.html,
so Angular's router takes over. Signed-out visitors go to the Django login first and come back.
"""

import mimetypes
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse
from django.views.decorators.http import require_GET

DIST = Path(getattr(settings, 'FRONTEND_DIST', settings.BASE_DIR / 'frontend' / 'dist' / 'zyenos-app' / 'browser'))
YEAR = 60 * 60 * 24 * 365


@require_GET
def asset(request, path):
    """A file of the build (main-ABC123.js, styles-…css, fonts, favicon). 404 if it isn't one."""
    file = (DIST / path).resolve()
    if DIST.resolve() not in file.parents or not file.is_file():
        raise Http404
    response = FileResponse(open(file, 'rb'), content_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
    hashed = '-' in file.stem and file.suffix in ('.js', '.css', '.woff2', '.woff', '.svg', '.png')
    response['Cache-Control'] = f'public, max-age={YEAR}, immutable' if hashed else 'no-cache'
    return response


@login_required
@require_GET
def index(request, path=''):
    if path and (DIST / path).is_file():
        return asset(request, path)
    index_file = DIST / 'index.html'
    if not index_file.is_file():
        return HttpResponse('The Angular app is not built yet: run `npm run build` in frontend/.', status=503,
                            content_type='text/plain')
    response = HttpResponse(index_file.read_bytes(), content_type='text/html; charset=utf-8')
    response['Cache-Control'] = 'no-cache'   # always the newest build; its hashed files are cached
    return response
