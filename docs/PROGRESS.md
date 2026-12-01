# Stage 1 implementation progress

Stage 1 implements the Django foundation, the Persian RTL public catalog and website accounts, read-only DRF catalog endpoints, PostgreSQL constraints and migrations, Django Admin, and a development sample catalog.

At the close of stage 1, reservation checkout, cancellation, payment, schedule management, reports, review workflows, mobile authentication, and Flutter were pending.

## Verification environment

- Dependencies installed from the pinned requirements on the existing pgAdmin CPython 3.13.14 runtime, with packages installed only in the ignored workspace tooling directory. The recommended developer runtime is Python 3.14.
- Database tests ran against a separate native PostgreSQL 17.11 cluster in the ignored workspace tooling directory. The application role was the database owner with development test database creation permission and without superuser access.
- Docker Compose configuration passed validation. The Docker daemon returned an access-denied error on this host, so the pinned 17.12 container was not started.

## Acceptance checks

| Command or check | Result |
| --- | --- |
| `pip install -r backend/requirements.txt` with a workspace target, then `pip check` | Packages installed. No broken requirements found. |
| `docker compose config --quiet` | Passed. |
| `manage.py check` | No issues identified. |
| `manage.py migrate --noinput` | All migrations applied including the trusted btree_gist extension and the enabled-slot exclusion constraint. |
| `manage.py makemigrations --check --dry-run` | No changes detected. |
| `manage.py seed_demo` twice | Succeeded twice. Automated verification confirmed unchanged counts and preservation of existing records. |
| `manage.py test apps --verbosity 2` | Seven tests passed on PostgreSQL. Coverage includes adjacent enabled slots, same-facility overlap rejection, simultaneous slots for separate facilities, re-enabling conflicting slots, hold/closure boundaries, public catalog access, and session account permissions. |
| `manage.py runserver 127.0.0.1:8000 --noreload` and HTTP smoke check | Home and health returned HTTP 200. |
| Desktop browser navigation | Reviewed the home layout and navigated from the tennis search result to the Aftab complex, its tennis facility, and the upcoming slot list. |
| 390 px browser viewport | The home hero stacked into one column, the image loaded, and the home and facility pages fit without page-level horizontal overflow. |
| PostgreSQL catalog inspection after two seed runs | Confirmed the half-open exclusion definition, three approved complexes, one pending complex, and 45 sample slots. |

Production deployment, device testing, and APK generation are outside stage 1.

## Windows setup follow-up

The Windows PATH resolved `python` to a Microsoft Store alias. Official CPython 3.14.10 from NuGet was extracted into the ignored workspace tooling directory and used to create `.venv`. The documented PowerShell install command succeeded, and `pip check` reported no broken requirements. Docker Compose PostgreSQL 17.12 was healthy. All migrations and demo seeding succeeded on that instance, and Django checks and all seven tests passed through the new virtual environment.

## Accounts and object permissions

Implemented website registration, login, POST-only logout, profile editing, and password changes. Website forms use CSRF and share validation with the versioned mobile account API. Mobile authentication uses one DRF token per account over HTTPS, with explicit local HTTP opt-in in the development environment. The website and API share rate limits for authentication.

The account migration provisioned customer and manager groups and enrolled existing accounts. Managers can read their complexes, facilities, and reservation history through an independent dashboard and scoped API. Customers can read their own bookings, payment attempts, refunds, and collections even after public suspension. Platform administrators can inspect records through Django Admin when they hold the relevant view permissions.

| Command or check | Result |
| --- | --- |
| `manage.py migrate --noinput` and `manage.py migrate --check` | Account group, throttle, and token migrations applied with none pending. Verified the existing demo manager's enrollment on the development database. |
| `manage.py check` and `manage.py makemigrations --check --dry-run` | No system issues or model drift. |
| `manage.py test apps --verbosity 1` | All 21 tests passed on Compose PostgreSQL 17.12, including real CSRF checks, valid and invalid account flows, redirect safety, rejected privilege fields, shared throttles, token and session revocation, and customer, manager, and administrator scope. |
| Development database smoke check | Health returned HTTP 200. The local account API returned HTTP 401 for an anonymous profile request. |

Reservation creation, lifecycle transitions, payment mutations, manager schedule editing, and the Flutter application remain pending.

## Stage 3
Implemented complex applications, audited moderation, owner-scoped facility creation/editing, image validation and re-encoding, and filtered discovery with availability-based prices. The demo seed provides three approved complexes and a pending example across two cities. PostgreSQL acceptance coverage includes rejection, approval, suspension, reactivation, cross-owner denial, deactivation, image checks, price filters, and private historical access. Checkout and automated cancellation remain part of the booking lifecycle stage.

## Stage 4

Implemented owner-scoped manager scheduling, weekly preview/apply, closure conflict checks, price and disable actions, PostgreSQL history protection, day navigation, public availability, and short-lived signed quotes for customers. Checkout, stale hold cleanup during checkout, and payment transitions are planned for stage 5.

## Stage 5

Implemented shared booking and payment transitions, pay-at-venue, demo attempts, retry, expiry, cancellation/refunds, attendance and separate collection. Website and token API use the same locked service. PostgreSQL acceptance tests exercise concurrent checkouts, retries, release and rebooking, and success racing with cancellation or expiry.

## Stage 6

Added owned-complex dashboard metrics, schedule grouping, booking filters, minimal contact snapshots, permission-scoped HTML and CSV reporting, review moderation and public review aggregates. The demo seed provides finished, no-show, cancelled and future reservations with sample payment and review records. PostgreSQL acceptance tests cover report boundaries, cross-manager access, CSV escaping, generic admin mutation denial, closure conflicts and verified review publication/withdrawal.

## Stage 7

Polished the responsive website and reservation journey, including local navigation icons, a mobile bottom bar, slot status labels, quote review, stale-price recovery with a preserved draft, booking filters, accessible action dialogs, and error pages. Browser acceptance used Chrome and a dedicated PostgreSQL test database. Checked home, directory, complex, and facility layouts at 360, 768, and 1440 pixels, then completed booking, price-change re-confirmation, cancellation and the manager closure-conflict flow. Representative screenshots are in `docs/screenshots/`.

## Stage 8

Implemented the standalone RTL Flutter customer app, secure token storage, server-verified checkout and payment outcomes, and reservation reconciliation by idempotency key. The live Flutter client test ran on the Windows Flutter test runner against an isolated Django/PostgreSQL live server. It registered and signed in, browsed facility availability, created pay-at-venue and demo reservations, retried a failed demo attempt on the original hold, and verified that both reservations appeared in the website manager panel. No physical Android device or configured emulator was available.

`flutter analyze` passed, all 7 Flutter unit tests passed, and all 58 Django tests passed on PostgreSQL. The debug-signed `mobile/build/app-demo.apk` (version `1.0.0+1`) targets Android API 36 and requires API 24 or later. Android build tools verified its signature and `armeabi-v7a`/`x86_64` ABIs. The ARM64 debug-engine download timed out, so ARM64-only devices require a fresh build with that dependency available. The demo artifact uses `http://127.0.0.1:8000` over `adb reverse`.

The ARM64 engine download subsequently completed. Android build tools verified the debug signature and `arm64-v8a` ABI of `mobile/build/app-demo-arm64.apk`, version `1.0.0+1`. The phone was disconnected during verification, so installation has not yet been tested.

## Stage 9

Reserved sample usernames against public registration and blocked production login and token access for those names. Expanded PostgreSQL coverage for database claim uniqueness, repeated expiry, historical snapshots, and the complete pay-at-venue and verified review journey. The final audit passed the combined 62-case run plus the targeted customer-to-review scenario, seven Flutter unit tests, the isolated Stage 4 schema upgrade, and repeat demo seeding. The rebuilt ARM64 APK and handover documents are in `release/`. The same APK checksum was previously installed and launched on the physical phone. Final full device journeys and host deployment were not exercised. See [final verification](../release/TEST-REPORT.md).
