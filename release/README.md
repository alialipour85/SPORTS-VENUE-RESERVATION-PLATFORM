# VarzeshYar handover

## Local operation

Install Python 3.14 and Docker Compose. From the repository root in PowerShell, run:

```powershell
python -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r backend/requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --wait db
& $python backend/manage.py migrate
& $python backend/manage.py seed_demo
& $python backend/manage.py createsuperuser
& $python backend/manage.py runserver 127.0.0.1:8000
```

Open the [site](http://127.0.0.1:8000/), [health check](http://127.0.0.1:8000/health/) or [platform administration](http://127.0.0.1:8000/admin/). To run a host PostgreSQL instance, point the `POSTGRES_*` settings at it and grant the migration role permission to create application tables and `btree_gist`. Django tests require a role that can create a disposable test database. Set a locally chosen valid `VARZESHYAR_DEMO_PASSWORD` and run `seed_demo --with-accounts` for the optional sample customer and owner. See the [demonstration](DEMO-SCRIPT.md).

Use `backend/manage.py expire_booking_holds` under the same environment as Django. In production, schedule it every minute through the host scheduler. Checkout also expires stale occupancy transactionally.

## Android

The hosted demonstration uses `https://varzeshyar.darkube.ir`. Its separate ARM64 debug build is `app-demo-online.apk`. It does not require ADB reverse or the development computer. The hosted database starts independently of the local demonstration database.

The bundled `app-demo.apk` is an ARM64 Android 7.0+ demonstration build signed with the Android debug key. It uses `http://127.0.0.1:8000` and requires ADB reverse forwarding to the development backend. From the repository root, with the phone authorized for USB debugging:

```powershell
adb devices
adb reverse tcp:8000 tcp:8000
adb install -r release/app-demo.apk
```

From `mobile/`, run `flutter pub get`, `flutter analyze`, `flutter test` and `flutter build apk --debug --target-platform android-arm64 --dart-define=API_BASE_URL=http://127.0.0.1:8000`. For emulator host routing, rebuild with `http://10.0.2.2:8000` and allow that host in development. Release builds require HTTPS and a separately provided signing configuration. See the [Android build guide](../mobile/README.md) and [API contract](API.md).

## Production preparation

Use an independent database, a new random `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, explicit `DJANGO_ALLOWED_HOSTS` and HTTPS-only trusted origins. Leave `DJANGO_TRUST_PROXY_HTTPS` unset unless the sole trusted proxy overwrites `X-Forwarded-Proto` and direct access to Django is blocked. Run `migrate`, `check --deploy` and `collectstatic --noinput`. Do not copy the development database or seed credentials into production.

Run `config.wsgi:application` from `backend/` under a provisioned WSGI server such as Gunicorn on Linux, bound to a private socket. A TLS reverse proxy serves requests and the `backend/staticfiles/` output at `/static/`. Serve uploaded files from `backend/media/` through separate media hosting, with executable content disabled. Neither PostgreSQL nor the WSGI socket should be publicly reachable. Configure log redaction for credentials and authorization headers, backups and the expiry schedule. Django `runserver` is for local development.

See [architecture](ARCHITECTURE.md), [test report](TEST-REPORT.md), and [limitations](KNOWN-LIMITATIONS.md).
