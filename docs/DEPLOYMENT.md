# Deployment guide: the Zyenos portal on a server

This guide puts the portal on GitHub and then runs it on another server (for example the shared services environment). [SETUP_GUIDE.md](SETUP_GUIDE.md) explains the first-time portal setup: the Standard organization, properties, users and Power BI. This guide covers moving the code and running it as a service.

**Contents**

1. [What gets deployed](#1-what-gets-deployed)
2. [Push the code to GitHub](#2-push-the-code-to-github)
3. [Server requirements](#3-server-requirements)
4. [Get the code on the server](#4-get-the-code-on-the-server)
5. [Database: new or copied](#5-database-new-or-copied)
6. [Production .env](#6-production-env)
7. [Build, migrate, check](#7-build-migrate-check)
8. [Run the web server](#8-run-the-web-server)
9. [Background jobs](#9-background-jobs)
10. [Daily load and scheduled tasks](#10-daily-load-and-scheduled-tasks)
11. [After deployment: checks](#11-after-deployment-checks)
12. [Updating a running server](#12-updating-a-running-server)
13. [Rolling back](#13-rolling-back)

---

## 1. What gets deployed

| Piece | In this Git repo? | How it gets to the server |
|---|---|---|
| Portal (`dajngo/bi`, Django) | Yes, `github.com/muhammadhamoud/zyenos` | `git clone` (section 4) |
| Compiled CSS `static/css/tailwind.css` | No (git-ignored) | Built on the server with `npm run build:css`, or copied |
| `.env` with passwords | No, and it must never be committed | Written by hand on the server (section 6) |
| `media/` (uploaded logos, upload files, Excel exports) | No | Copied from the old server if you want to keep them |
| ROI loader (`roi_project/process_xml.py`, `roi_loader/`) and `run_load.bat` | No, the `roi_project` root is not a Git repo | Copied separately, with its own `.env` (see the loader README) |
| Database `portal` (the portal: schemas `portal`, `settings`, `powerbi`, `dataops`) | No | New (section 5A) or copied with `pg_dump` (section 5B) |
| Database `opera` (hotel data: loader schemas + `dashboard`) | No | Loaded by the ROI loader, or copied with `pg_dump` (section 5B) |

## 2. Push the code to GitHub

Run these from `dajngo/bi` on your own machine.

### 2.1 Before the first push

| Check | How |
|---|---|
| The GitHub repository is **private** | GitHub → repository → *Settings* → *General* → *Danger zone* shows "Make public" when it is private |
| `.env` is not tracked | `git ls-files .env` prints nothing |
| No database, logs or uploads are tracked | `git status --short --untracked-files=all` lists no `.sqlite3`, `media/`, `logs/`, `.xml` or `.xlsx` files |
| No real passwords in the code | Passwords come from `.env` only. `seed_demo_users.py` holds a demo-only password for demo users on a test database |
| Git knows who you are | `git config user.name "Your Name"` and `git config user.email you@company.com` (once per machine) |

**Migrations were rebuilt.** The old migration files of several apps (`kpi`, `metrics`, `security`, `files`, `ingestion`, …) are deleted and replaced by new `0001_initial` files. This works for a new database and for a copy of the current database (section 5B), which already records the new migrations. Do not run the new code against an old database that still has the old migration history. Copy the current database instead.

### 2.2 Commit and push

```powershell
git status                       # review what will be committed
git add -A
git commit -m "Portal: site information, legal pages, attribute filters and bulk delete, Excel filters, deployment guide"
git push origin main
```

Later updates use the same three commands. Tag a release you deploy, so you can go back to it (section 13):

```powershell
git tag v2026.12.05
git push origin v2026.12.05
```

## 3. Server requirements

| Need | Version | Notes |
|---|---|---|
| Python | 3.12 (3.10+ works) | 64-bit. `lightgbm` is pinned to 4.6.0 because 4.7.0 crashes on Windows |
| PostgreSQL | 15 or newer | Can be on the same server or a separate one |
| Node.js | 18+ | Only to build the CSS. You can build on your machine and copy `static/css/tailwind.css` instead |
| Git | any | To clone and update |
| A web server in front | IIS, nginx or similar | HTTPS, and it serves `/media/` (section 8.3) |
| Outbound access | | PostgreSQL, SMTP for e-mail, `login.microsoftonline.com` and `api.powerbi.com` for Power BI, the SFTP host for the loader |

Which server process runs Django depends on the operating system:

| Server OS | Django runs under | Kept running by |
|---|---|---|
| Linux | `gunicorn` (already in `requirements.txt`) | systemd |
| Windows | `waitress` (`pip install waitress`), because gunicorn does not run on Windows | A Windows service (NSSM) or Task Scheduler "at startup" |

## 4. Get the code on the server

Choose a folder, for example `D:\apps\roi_project\dajngo\bi` (Windows) or `/srv/roi_project/dajngo/bi` (Linux). Keep the `roi_project\dajngo\bi` layout if the loader runs on the same server, because `run_load.bat` and the data-ops pages expect the portal two levels below the loader.

```powershell
git clone https://github.com/muhammadhamoud/zyenos.git D:\apps\roi_project\dajngo\bi
cd D:\apps\roi_project\dajngo\bi
python -m venv .venv
.venv\Scripts\activate                    # Linux: source .venv/bin/activate
pip install -r requirements.txt           # not requirements-dev.txt on a server
pip install waitress                      # Windows only
npm install
npm run build:css                         # creates static/css/tailwind.css
```

A private repository asks for a login when you clone. Use a GitHub *fine-grained personal access token* with read-only access to this one repository, or a deploy key. Do not use your own password.

## 5. Database: new or copied

The portal and the hotel data are two databases (README, *Database configuration*): `portal` holds Django's tables,
`opera` holds what the ROI loader writes. They can be on the same server or on different ones, and the portal database
may also be MySQL or SQL Server / Azure SQL. The steps below use PostgreSQL for both on one server.

### 5A. New, empty databases

Follow [SETUP_GUIDE.md](SETUP_GUIDE.md) sections 4 to 6, as postgres, on the new server:

1. In `opera`: `scripts/db_roles.sql` (edit the values at the top first), then `\password portal_app`.
2. In `opera`: `scripts/dashboard_views.sql`, then `scripts/grant_etl_read.sql`.
3. `scripts/portal_database.sql` (creates `portal`, owned by portal_app), then in `portal`: `scripts/app_schemas.sql`, and `scripts/performance.sql` once there is data.
4. Load the Opera data with the ROI loader.
5. `python manage.py setup_portal` (section 7 below): it runs `migrate` on `portal`.

Users, mappings, budgets and reports then have to be set up again.

### 5B. Copies of the current databases (keeps users, mappings, budgets)

On the current machine, as postgres. Stop the portal and the loader first, so nothing changes during the dump:

```powershell
pg_dump -U postgres -d portal -Fc -f portal_2026-12-06.dump
pg_dump -U postgres -d opera  -Fc -f opera_2026-12-06.dump
```

On the new server, as postgres:

```powershell
createdb -U postgres opera
psql -U postgres -d opera -c "CREATE ROLE portal_app LOGIN"     # skip if it exists; db_roles.sql sets the rest
pg_restore -U postgres -d opera --no-owner opera_2026-12-06.dump
psql -U postgres -d opera -f scripts\db_roles.sql              # role and read grants for portal_app
psql -U postgres -d opera -f scripts\dashboard_views.sql       # dashboard views and the tables the portal writes
createdb -U postgres -O portal_app portal
pg_restore -U postgres -d portal portal_2026-12-06.dump
```

Then set the password with `\password portal_app` and put it in `.env`. The dumps hold user accounts and every hotel's data, so move them over an internal share or SFTP, never by e-mail or chat, and delete them afterwards.

## 6. Production .env

Copy `.env.example` to `.env` on the server and change these values. Never copy `.env` from your machine, and never commit it.

| Setting | Production value |
|---|---|
| `DJANGO_SECRET_KEY` | New and long: `python -c "import secrets; print(secrets.token_urlsafe(50))"`. Changing it signs every user out |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_ALLOWED_HOSTS` | The server's host names, for example `bi.example.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://bi.example.com` |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_SCHEMA` | The portal database: `portal`, `portal_app`, its password, the database host, `5432`, `portal` (`DB_ENGINE` for MySQL or SQL Server) |
| `OPERA_DB_NAME`, and `OPERA_DB_HOST`, `OPERA_DB_USER`, `OPERA_DB_PASSWORD`, `OPERA_DB_PORT` when the hotel data is elsewhere | The hotel data database: `opera`; the others default to the portal's |
| `TAILWIND_USE_CDN` | `False` (uses the compiled CSS) |
| `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | `True` once HTTPS works |
| `USE_X_FORWARDED_PROTO` | `True` when IIS or nginx ends HTTPS and passes requests on over HTTP |
| `SECURE_HSTS_SECONDS` | Leave at `0` until HTTPS has worked for a few days, then `31536000` |
| `EMAIL_BACKEND` and `EMAIL_*` | `django.core.mail.backends.smtp.EmailBackend` and the company SMTP server. The default only prints e-mails to the console |
| `DEFAULT_FROM_EMAIL` | For example `Zyenos <noreply@yourdomain.com>` |
| `POWERBI_*` | The service principal of the embedded reports |
| `APP_COMPANY` | The legal owner shown in the sign-in footer (optional) |
| `JOBS_MODE` | `worker` when the web server runs several processes (section 9) |
| `ROI_LANDING_DIR` | The loader's landing folder, if it is not `../../data/incoming` |

**Settings module.** `manage.py` and `config/wsgi.py` use `config.settings.dev` unless told otherwise. On the server, set `DJANGO_SETTINGS_MODULE=config.settings.prod` as a system or service environment variable. Putting it in `.env` is not enough, because the module is chosen before `.env` is read. `prod` refuses to start without `DJANGO_SECRET_KEY` and switches on the secure cookie settings.

## 7. Build, migrate, check

With the virtual environment active and `DJANGO_SETTINGS_MODULE=config.settings.prod` set:

```powershell
python manage.py check --deploy          # security settings; fix every warning you can
python manage.py migrate                 # includes siteinfo 0001–0004 on the first deploy
python manage.py createcachetable        # login lock-out counters and site information cache
python manage.py collectstatic --noinput # into STATIC_ROOT (staticfiles/), served by WhiteNoise
python manage.py setup_portal --check    # what is done and what is left
```

On a new database, run `python manage.py setup_portal` without `--check` (SETUP_GUIDE section 6). Then open *Django admin → Site information* to set the logo, company and the Terms of Use and Privacy Policy texts. **The built-in legal texts are placeholders: have them reviewed before going live.**

## 8. Run the web server

### 8.1 Linux: gunicorn + systemd

`/etc/systemd/system/zyenos.service`:

```ini
[Unit]
Description=Zyenos portal
After=network.target

[Service]
User=zyenos
WorkingDirectory=/srv/roi_project/dajngo/bi
Environment=DJANGO_SETTINGS_MODULE=config.settings.prod
ExecStart=/srv/roi_project/dajngo/bi/.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3 --timeout 300
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now zyenos
```

`--timeout 300` leaves time for large uploads and Excel imports.

### 8.2 Windows: waitress as a service

Test it first in a console:

```powershell
$env:DJANGO_SETTINGS_MODULE = "config.settings.prod"
.venv\Scripts\waitress-serve --listen=127.0.0.1:8000 --threads=8 --channel-timeout=300 config.wsgi:application
```

Then install it as a service with [NSSM](https://nssm.cc/), as administrator:

```powershell
nssm install Zyenos D:\apps\roi_project\dajngo\bi\.venv\Scripts\waitress-serve.exe "--listen=127.0.0.1:8000 --threads=8 --channel-timeout=300 config.wsgi:application"
nssm set Zyenos AppDirectory D:\apps\roi_project\dajngo\bi
nssm set Zyenos AppEnvironmentExtra DJANGO_SETTINGS_MODULE=config.settings.prod
nssm start Zyenos
```

### 8.3 The front web server (IIS or nginx)

The front server ends HTTPS, passes requests to `127.0.0.1:8000`, and serves `/media/` itself. Django serves `/media/` only when `DEBUG=True`, so without this step uploaded logos and favicons don't show.

| Path | Goes to |
|---|---|
| `/media/` | The folder `MEDIA_ROOT` (`dajngo/bi/media`), served directly |
| everything else, including `/static/` | `http://127.0.0.1:8000` (WhiteNoise serves the static files) |

nginx example:

```nginx
server {
    listen 443 ssl;
    server_name bi.example.com;
    client_max_body_size 1100m;          # ROI_UPLOAD_MAX_MB is 1024 by default

    location /media/ { alias /srv/roi_project/dajngo/bi/media/; }
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300;
    }
}
```

IIS: install *URL Rewrite* and *Application Request Routing*, then add a reverse-proxy rule to `http://127.0.0.1:8000`, a virtual directory `media` pointing at the `media` folder, and raise *maxAllowedContentLength* for large uploads. Forward the `X-Forwarded-Proto` header and set `USE_X_FORWARDED_PROTO=True`.

## 9. Background jobs

Code syncs, standard mappings, Excel imports and exports run as background jobs.

| `JOBS_MODE` | Who runs the jobs | Use when |
|---|---|---|
| `thread` (default) | Threads inside the web server | One web server process (waitress with threads) |
| `worker` | A separate `python manage.py run_jobs` process | Several processes (gunicorn `--workers 3`), so a restart does not cut jobs short |

For `worker`, run `run_jobs` as a second service with the same folder, virtual environment and `DJANGO_SETTINGS_MODULE`. Use systemd `ExecStart=… /.venv/bin/python manage.py run_jobs`, or a second NSSM service with `python.exe manage.py run_jobs`. A job cut off by a restart is marked failed after `JOBS_STALE_MINUTES` (15) and can be started again.

## 10. Daily load and scheduled tasks

`run_load.bat` in the `roi_project` folder loads the files and then runs the portal steps (`dataops_sync`, `sync_opera_codes --changed --commit --notify`, `forecast_system --changed`). On the new server:

1. Copy the loader (`process_xml.py`, `roi_loader/`, `requirements.txt`, `run_load.bat`) into the `roi_project` folder above `dajngo\bi`, create its virtual environment, and write its own `.env` from `.env.example`. **SFTP stays read-only.**
2. Make sure the portal steps run with `DJANGO_SETTINGS_MODULE=config.settings.prod` (system environment variable, or add `set DJANGO_SETTINGS_MODULE=config.settings.prod` near the top of `run_load.bat`).
3. Windows Task Scheduler: a daily task at about 06:00 running `run_load.bat`, "Run whether user is logged on or not", under a service account that can read both `.env` files.
4. Weekly, optional: `python manage.py setup_portal --check`, written to a log.

Check `logs\load.log` after the first scheduled run.

## 11. After deployment: checks

| Check | Expected |
|---|---|
| `python manage.py check --deploy` | No errors |
| `python manage.py setup_portal --check` | Every step `ok`, or a clear *todo* |
| `python scripts/smoke.py` | Every main page loads |
| Open `https://<host>/accounts/login/` | Site logo, name and footer; the page is styled (if not, the CSS was not built or collected) |
| Sign in, open Dashboard, Mappings, Budget | Data for your properties |
| *Forgot password?* with your own address | The e-mail arrives through SMTP, with the theme colours |
| Upload a logo in *Site information* | It shows on the sign-in page (if not, `/media/` is not served, section 8.3) |
| Start a code sync on *Mappings* | It finishes and the bell shows the result (if it stays queued with `JOBS_MODE=worker`, `run_jobs` is not running) |
| A Power BI report | It embeds (if not, check `POWERBI_*`) |
| The next morning | `logs\load.log` shows the load and the portal steps |

## 12. Updating a running server

```powershell
cd D:\apps\roi_project\dajngo\bi
git pull origin main                     # or: git checkout v2026.12.20
.venv\Scripts\activate
pip install -r requirements.txt
npm run build:css
python manage.py migrate
python manage.py collectstatic --noinput
nssm restart Zyenos                      # Linux: sudo systemctl restart zyenos (and the run_jobs service)
```

If the update changed `scripts/dashboard_views.sql`, run it again as postgres. The README changelog says which updates need this. Take a `pg_dump` before an update that has migrations.

## 13. Rolling back

1. `git checkout <previous tag>` and repeat the steps of section 12 without `migrate`.
2. If the update ran migrations that the old code cannot work with, restore the `pg_dump` taken before the update (`pg_restore --clean`). Django migrations are not rolled back by checking out old code.
3. Restart the services.
