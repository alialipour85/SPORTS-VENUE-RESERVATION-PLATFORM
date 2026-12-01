# Final verification report

## Environment and artifact

Windows, Python 3.14.10, Django 5.2.19, DRF 3.18.3, psycopg 3.3.9, PostgreSQL 17.12, Flutter 3.50.1, Dart 3.14.0, JDK 17, Android SDK 36 and headless Chrome. Git base revision `4a13f461254043b633926e96b8d0626c355b2bc1` on `Develop`. The release was built from the current working tree, which includes changes beyond that commit.

`app-demo.apk` is version `1.0.0+1`, package `ir.varzeshyar.varzeshyar`, ABI `arm64-v8a`, minimum API 24 and target API 36. It uses `API_BASE_URL=http://127.0.0.1:8000` and Android debug signing. Android build tools verified APK Signature Scheme v2 and the ABI. SHA-256 `1FA8805909463D38375134472F4643F95F0203929BE15B2AC3A13443338F7D5C`.

## Commands

```powershell
& ./.venv/Scripts/python.exe backend/manage.py test apps --noinput
& ./.venv/Scripts/python.exe backend/manage.py check
& ./.venv/Scripts/python.exe backend/manage.py makemigrations --check --dry-run
& ./.venv/Scripts/python.exe backend/manage.py migrate --check
& ./.venv/Scripts/python.exe backend/manage.py collectstatic --noinput --dry-run
# Set production values before the deployment check.
& ./.venv/Scripts/python.exe backend/manage.py check --deploy
```

Flutter analysis had no issues and seven unit tests passed. The live test uses `mobile/test/backend_live_test.dart` against a running Django/PostgreSQL test server. Repeat it with `TEST_API_URL`, `TEST_VENUE_ID` and `TEST_BOOKING_DAY` documented in the [mobile guide](../mobile/README.md).

The combined audit run passed 62 cases under `manage.py test apps audit_browser mobile_live_backend --noinput`, including the two local integration harnesses. A subsequent targeted PostgreSQL run also passed `BookingLifecycleTests.test_registered_customer_checkout_collection_completion_and_review`, which chains registration, discovery, quote, checkout, manager collection and completion, and public verified review. Django system and migration checks passed with no model drift or unapplied migrations. The static collection dry run passed. The local browser and mobile harnesses used independent fixtures in the disposable test database.

The schema upgrade used the backend exported from Git revision `4088252`, migrated and seeded it in a disposable PostgreSQL database, then applied the current migration graph. All four original complex IDs survived. Running the current seed twice produced the same counts of four complexes, five facilities, 49 slots and five reservations. The regular test runner also created a fresh PostgreSQL database and applied the current migration graph.

## Coverage and evidence

- `BookingLifecycleTests` uses separate worker threads, Django thread-local PostgreSQL connections and a barrier. Competing customers produce one active claim. Identical concurrent retries produce one reservation, and different payload reuse conflicts. A direct ORM insert of a second claim on the same slot raises database `IntegrityError`. Payment races, repeated callbacks, cancellation, repeated expiry, stale callbacks after rebooking, wallet overspend and refund idempotency are covered.
- PostgreSQL schedule tests verify adjacency, overlap, two facilities, duplicate generation, local date boundaries, closure conflicts and immutable referenced intervals. Quote tests cover changes and invalid signed terms. Checkout and closure writers use the shared locking order documented in the [architecture](ARCHITECTURE.md).
- Backend cases cover CSRF, signup and login, customer history, cross-owner actions and export, early attendance restrictions, cutoff, independent cash collection, immutable snapshots, report clipping, and review eligibility and moderation. The related-object and pagination review inspected catalog and reservation querysets and aggregate reports. No query-count performance improvement is claimed.
- Browser automation used a live Django server and Chrome at 360, 768 and 1440 pixels. It exercised discovery, checkout, price-change recovery, cancellation, dark mode, wallet, profile, and a manager closure conflict. The independent Flutter live test exercises registration, pay-at-venue, failed demo payment, retry and success, booking list, manager visibility and logout against Django.
- Production configuration refuses sample-account seeding and denies public registration of the demo username namespace. Production login and previously issued mobile tokens for those sample names are rejected. The demo payment action is unavailable with `DEBUG=False`. Deployment check warnings `security.W005` and `security.W021` remain. HSTS covers the application host. Subdomain coverage and preload require review of the production domain and its subdomains.

## Unexecuted checks

- The phone was disconnected during the final audit. The same APK checksum was previously installed and launched by ADB, but a full final on-device booking, review and background/resume session was not executed. Flutter tests cover hold timing and retry reconciliation independently.
- Production HTTPS routing, release-signing credentials, media hosting and expiry scheduler operation were not exercised on a production host. No real payment provider or deployment was commissioned.
