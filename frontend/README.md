# Zyenos Angular app

The new frontend of the portal: Angular 22, standalone components, signals, no zone.js, Tailwind v4 with the
Django design CSS (`../static/css`, `../static/src/tokens.css`), so it looks the same as the Django pages.

It is served by Django at the **site root** (`/dashboard`, `/reports/groups/x`) on the same domain and talks to the API at **/api/app/** (`apps/api/app/`),
signed in with Django's session cookie and protected by Django's CSRF token. Pages not ported yet open their
Django version: the menus get an Angular route or a Django URL per item from the API (`apps/api/app/navigation.py`).

## Develop

Needs Node 22.22+ / 24 / 26. Start Django on port 8000, then:

```powershell
cd frontend
npm install
npm start            # ng serve on http://localhost:4200/, passes /api, /accounts, /static and the Django pages (paths ending in /) to :8000
```

Sign in through the Django login (it opens by itself) and you land back in the app.

## Build (before every commit that changes the app)

```powershell
npm run build        # writes dist/zyenos-app/browser, which Django serves at the site root (apps/api/app/spa.py)
```

The build is committed because the server only runs `git pull` and `collectstatic`. Each build replaces the hashed
files, so stage it with `git add -A frontend/dist` (old files removed, new ones added).

## Installable app (PWA)

| File | What |
|---|---|
| `public/manifest.webmanifest` | Name, start URL `/` (id stays `/app/`, so installed apps update in place), scope `/` (Django pages stay in the app window), colours, icons. Django replaces the name with the site's (`apps/api/app/spa.py`) |
| `public/icons/` | `icon-192/512.png` (desktop, rounded tile), `icon-maskable-192/512.png` (Android, logo inside the safe circle), `apple-touch-icon.png` (180, opaque) |
| `ngsw-config.json` | Angular service worker: the start files are prefetched, lazy chunks and images cached when used, navigations network-first. The manifest is left out on purpose (Django changes it, the worker would refuse the hash) |
| `src/app/shared/install.ts` | `InstallService` (install offer, iPhone detection), `InstallBanner` (first visit only), `AppUpdates` (a new build loads at the next page change) |

The service worker is only in the production build (`ng build`), not in `ng serve`. To try it locally, build and open
`http://localhost:8000/` (localhost counts as secure; elsewhere it needs HTTPS).

## Layout

| Path | What |
|---|---|
| `src/app/core/` | API client, session store (user, menus, scope: loaded once), theme, progress, auth and CSRF handling |
| `src/app/layout/` | The shell: sidebar, header, scope picker, Reports menu, user menu |
| `src/app/pages/` | One folder per section (the route is in `app.routes.ts`) |
| `src/app/shared/` | Small reusable pieces (logo, click-outside, install banner) |

## Porting a section

1. API: add views to `apps/api/app/` (reuse the Django view's services so both show the same data) and tests.
2. Page: a component under `src/app/pages/<section>/`, a route in `src/app/app.routes.ts`.
3. Menus: add the Django URL name to `ANGULAR_ROUTES` in `apps/api/app/navigation.py`.
4. `npm run build`, check in the browser, update the README roadmap.
