# VarzeshYar

VarzeshYar is a Persian, right-to-left sports venue reservation university project. A complex is a location operated by a manager. A facility is an individually bookable resource inside that complex.

The project provides a public catalog, facility schedules, customer reservations, demo payments, verified reviews, and a scoped manager dashboard. The native Flutter customer app uses the same Django APIs. Build and installation instructions are in the [Android app guide](mobile/README.md).

## Local setup

Install Python 3.14 and Docker Compose. The pinned dependency set also installs on Python 3.13. Run from the repository root in PowerShell. Verify that the Python command works and creates the virtual environment before installing packages.

```powershell
python --version
python -m venv .venv
& "./.venv/Scripts/python.exe" -m pip install -r backend/requirements.txt
```

On Windows, if `python --version` opens the Microsoft Store or fails, install Python from [Python.org](https://www.python.org/downloads/windows/) and reopen PowerShell before trying again. If the Windows Python launcher is available, `py -3.14 -m venv .venv` can select Python 3.14 explicitly.

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
docker compose up -d --wait db
& "./.venv/Scripts/python.exe" backend/manage.py migrate
& "./.venv/Scripts/python.exe" backend/manage.py seed_demo
& "./.venv/Scripts/python.exe" backend/manage.py runserver
```

Open [the website](http://127.0.0.1:8000/) or [the health endpoint](http://127.0.0.1:8000/health/). On Linux or macOS, use `cp`, `python3` to create the virtual environment, and `.venv/bin/python` to run commands.

For an existing local PostgreSQL instance, set `POSTGRES_HOST` and `POSTGRES_PORT` in `.env`. Create the application role and database using the credentials configured there. The migration role needs permission to create application tables and the trusted `btree_gist` extension in that database. Django tests need permission to create a separate test database. The Compose service supplies a development role with those permissions on first initialization.

To use Django Admin, run `python backend/manage.py createsuperuser` with the active project interpreter and open [the administration area](http://127.0.0.1:8000/admin/). For optional local sample logins, set `VARZESHYAR_DEMO_PASSWORD` to a password that passes Django validators and rerun `seed_demo --with-accounts`. The usernames are `_varzeshyar_demo_customer` and `_varzeshyar_demo_owner`. An existing sample password is preserved across seed runs.

On an existing checkout, rerun `migrate` to install the mobile token and account-permission tables and enroll existing customers and managers. To provision a manager, use a superuser in Django Admin to assign the manager role and select that user as the owner of one or more complexes. The manager signs in through the website and uses `/manager/` without Django staff access.

For local HTTP account API requests set `MOBILE_AUTH_ALLOW_HTTP=1` in a development `.env` with `DJANGO_DEBUG=1`. Restart Django after editing environment settings. Use JSON for API account writes.

## Verification

```powershell
python backend/manage.py check
python backend/manage.py makemigrations --check --dry-run
python backend/manage.py test apps
```

Use your active project interpreter. Tests run against PostgreSQL and create a separate test database.

## Production configuration

Supply a random `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, explicit host names and trusted HTTPS origins, and dedicated database credentials. Deploy through a WSGI or ASGI server behind HTTPS. Configure static delivery from `collectstatic` and serve uploads through a separate media origin or hosting layer. The Compose configuration and seeded catalog are for local development.

Set `DJANGO_TRUST_PROXY_HTTPS=1` only when the backend is reachable solely through a trusted proxy that overwrites `X-Forwarded-Proto` with the actual client scheme. Django's login limits use the peer address it receives in `REMOTE_ADDR`. Apply client-IP-based limits at the reverse proxy when Django sees a shared proxy address. Application throttling alone cannot comprehensively protect against distributed abuse. Keep authentication headers and request bodies out of access logs. The native API uses no CORS configuration.

- [API reference](docs/API.md)
- [Architecture and decisions](docs/DECISIONS.md)
- [Implementation and verification progress](docs/PROGRESS.md)
- [Persian setup and presentation guide](docs/GUIDE.fa.md)
- [Final handover and installation](release/README.md)
