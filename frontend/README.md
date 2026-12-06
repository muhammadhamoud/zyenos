# Zyenos Angular app

The new frontend of the portal: Angular 22, standalone components, signals, no zone.js, Tailwind v4 with the
Django design CSS (`../static/css`, `../static/src/tokens.css`), so it looks the same as the Django pages.

It is served by Django at **/app/** on the same domain and talks to the API at **/api/app/** (`apps/api/app/`),
signed in with Django's session cookie and protected by Django's CSRF token. Pages not ported yet open their
Django version: the menus get an Angular route or a Django URL per item from the API (`apps/api/app/navigation.py`).

## Develop

Needs Node 22.22+ / 24 / 26. Start Django on port 8000, then:

```powershell
cd frontend
npm install
npm start            # ng serve on http://localhost:4200/app/, passes /api, /accounts, /static and the Django pages to :8000
```

Sign in through the Django login (it opens by itself) and you land back in the app.

## Build (before every commit that changes the app)

```powershell
npm run build        # writes dist/zyenos-app/browser, which Django serves at /app/ (apps/api/app/spa.py)
```

The build is committed because the server only runs `git pull` and `collectstatic`. Each build replaces the hashed
files, so stage it with `git add -A frontend/dist` (old files removed, new ones added).

## Layout

| Path | What |
|---|---|
| `src/app/core/` | API client, session store (user, menus, scope: loaded once), theme, progress, auth and CSRF handling |
| `src/app/layout/` | The shell: sidebar, header, scope picker, Reports menu, user menu |
| `src/app/pages/` | One folder per section (the route is in `app.routes.ts`) |
| `src/app/shared/` | Small reusable pieces (logo, click-outside) |

## Porting a section

1. API: add views to `apps/api/app/` (reuse the Django view's services so both show the same data) and tests.
2. Page: a component under `src/app/pages/<section>/`, a route in `src/app/app.routes.ts`.
3. Menus: add the Django URL name to `ANGULAR_ROUTES` in `apps/api/app/navigation.py`.
4. `npm run build`, check in the browser, update the README roadmap.
