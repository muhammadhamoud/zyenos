"""
The API of the Angular app (frontend/), under /api/app/.

Session authentication only: the Angular app is served on the same domain (at the site root), so it uses Django's own
login, session cookie and CSRF protection (header X-CSRFToken on every change). Plain JSON, no envelope.
"""
