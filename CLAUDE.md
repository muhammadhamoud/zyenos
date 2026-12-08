# CLAUDE.md (dajngo/bi: the Zyenos portal)

Django 5.2 portal plus an Angular 22 app being ported section by section. README.md is the full reference (884 lines):
read only the section you need (`grep -n "^## \|^### " README.md`), never the whole file.

## Layout

| Path | What |
|---|---|
| `config/settings/base.py` | All settings from `.env`. Two databases: `default` = portal (`DB_*`, any engine), `opera` = hotel data (`OPERA_DB_*`, PostgreSQL, read-only except `dashboard.*`). `config/db_router.py`, `config/storage.py` (static) |
| `apps/core/common/dbvendor.py` | The only way to reach hotel data: `opera_data_available()`, `opera_cursor()`, `opera_atomic()`. Never join portal and opera tables in one SQL statement |
| `apps/api/app/` | The Angular app's API (`/api/app/`), one module per section: `views.py` (bootstrap, scope, dashboard, reports), `inbox.py`, `help.py`, `dataops.py`, `exchange.py`, `properties.py`. `navigation.py` `ANGULAR_ROUTES` = which Django URL names have an Angular page. `tests.py` covers all of it |
| `frontend/` | Angular app, served by Django at the site root (`/dashboard`; `apps/api/app/spa.py`, the last pattern of `config/urls.py`). Its routes have no trailing slash, Django pages do. Old `/app/...` links redirect. `src/app/pages/<section>/`, routes in `src/app/app.routes.ts`. Its build `frontend/dist` is committed |
| `static/vendor/` | htmx, Alpine, Font Awesome, Inter, Chart.js, Power BI client, copied by `npm run vendor` (`scripts/vendor.mjs`), committed |

## Commands

```bash
.venv/Scripts/python manage.py check
DB_ENGINE=django.db.backends.sqlite3 DB_NAME=<scratch>/t.sqlite3 .venv/Scripts/python manage.py test --noinput   # the portal login can't create a PostgreSQL test DB
cd frontend && npx ng build                      # then: git add -A frontend/dist
npm run vendor                                   # after changing a library version in package.json
STATIC_ROOT=<scratch>/s .venv/Scripts/python manage.py collectstatic --noinput   # must pass: the server runs it
```

## Porting a section to Angular (the recipe used so far)

1. Read the Django view and template of the section.
2. API module in `apps/api/app/<section>.py`: reuse the Django view's services and forms. Move shared rules into the app's `services.py` and make the Django view call them too, so both behave the same.
3. URLs in `apps/api/app/urls.py`, routes in `navigation.py` `ANGULAR_ROUTES`: from then on the Django page redirects to the Angular one (`apps/api/app/middleware.py`; its tests must use `@override_settings(ANGULAR_FRONTEND=False)` or `?classic=1`).
4. Angular: `pages/<section>/` with `*.models.ts`, `*.api.ts` and components that use the same CSS classes as the Django template.
5. Tests in `apps/api/app/tests.py` (access rules first), a browser check, a README changelog row and the roadmap status (README, *Angular app*), then commit.

## Rules

- Commit after each change (the user's standing rule); push only when asked. Never commit `.env`.
- Never read `.env` or print secrets. The server does `git pull`, `collectstatic`, restart: no npm, so commit `frontend/dist` and `static/vendor`.
- `collectstatic` checks every `url()` and `@import` in CSS and every source map in JS: a vendored file must not name a file we don't ship.
- `apps/usage/` is live (usage report, `apps/api/app/usage.py`); `apps/insights/` is still an empty placeholder for the AI Insights page.
- Never use the browser's `confirm()`, `alert()` or `prompt()`: Angular uses `askConfirm()` (`frontend/src/app/shared/confirm.ts`), Django pages `data-confirm` (`static/js/confirm_dialog.js`), both the same themed dialog.
