# Architecture and decisions

## Stack and repository

Django 5.2 LTS runs the server-rendered website and the DRF catalog API on PostgreSQL. Python 3.14 is the suggested interpreter and PostgreSQL 17.12 is the Compose target. The exact Python packages, including transitive requirements, are pinned in `backend/requirements.txt`. The PostgreSQL driver uses its corresponding binary wheel. These choices follow the official compatibility and release information for [Django 5.2](https://docs.djangoproject.com/en/5.2/releases/5.2/), [Django LTS releases](https://www.djangoproject.com/download/), [DRF 3.18.3](https://pypi.org/project/djangorestframework/3.18.3/), [Python 3.14.10](https://www.python.org/downloads/release/python-31410/), and [PostgreSQL](https://www.postgresql.org/support/versioning/).

`backend/config` holds deployment configuration. The Django apps own accounts, venues, schedules, bookings, payments and reviews. The public catalog module is shared by the HTML and API. The schedule service is the shared read-side entry point for availability. `mobile/` contains the native Flutter customer application.

## Schedule integrity

`TimeSlot.starts_at` and `ends_at` are the authoritative timezone-aware timestamps. PostgreSQL enforces `ends_at > starts_at` and uses the following exclusion constraint:

```sql
EXCLUDE USING gist (
    facility_id WITH =,
    TSTZRANGE(starts_at, ends_at, '[)') WITH &&
) WHERE (enabled)
```

The initial schedule migration installs the trusted [btree_gist extension](https://www.postgresql.org/docs/17/btree-gist.html) before creating the constraint. Adjacent intervals and overlapping intervals on different facilities are legal. Disabled intervals may overlap. Re-enabling invokes the same constraint. The shared read query uses `starts_at > now`, excludes overlapping closures and active claims, and treats a hold with `hold_expires_at <= now` as stale for display. Checkout must later recheck under lock. The UI uses localized Gregorian dates with Tehran times.

The canonical mutation lock order for future services is Facility, TimeSlot in primary-key order, Reservation, then payment records. The seed command serializes schedule writes by locking each facility before checking its schedules and closures. Stage 1 offers no administrator-editable slot, reservation, or payment forms.

## Reservation and payment records

`BookingClaim.slot` and `BookingClaim.reservation` are unique. Stage 1 defines the schema for reservation lifecycle states, customer-scoped idempotency, venue/facility/price/timestamp/cutoff snapshots, payment attempts, simulated refunds, collections and reviews. Booking and payment service transitions must enforce snapshot immutability, correct claim ownership and lifecycle rules when those workflows are added. A successful attempt and refund are naturally capped by database constraints. Facility capacity is informational.

## Accounts, presentation and sample data

Public registration creates customers using Django session authentication and CSRF protection. Managers use a dedicated role. Django Admin requires both the platform administrator role and Django staff access. `createsuperuser` assigns the platform administrator role. The demo owner is created inactive with an unusable password, and opting into sample logins requires DEBUG and a supplied password.

Accounts use Django's existing first name, last name, and email fields plus the project's phone field. Website forms and mobile JSON share the Django form validators. The account migration creates the reserved `Customers` and `Complex Managers` groups with the `accounts.access_customer_area` and `accounts.access_manager_dashboard` permissions respectively, and enrolls existing accounts. Future role saves synchronize the reserved memberships. Custom groups remain available for separate delegated permissions.

Role and permission checks gate the shared private querysets. Manager facility lookup checks its parent complex and its current owner. Manager reservation access uses the snapshotted complex identifier matched to current ownership. Public approval and active-state filters are independent of these private querysets. Administrative inspection requires the administrator role, Django staff status, and the matching model view permission. Account, role, and group changes in Django Admin require Django superuser access. Django Admin keeps reservation and payment inspection read-only.

Mobile routes use DRF's one-token-per-account authentication with explicit local HTTP opt-in. Logout and password mutation serialize token revocation with token issuance using the user's database row. Django keeps the current website session after a website password change. Token values are excluded from the Django Admin interface. The rate limiter stores HMAC-derived source IP keys and locks counters in PostgreSQL, providing shared fixed windows across workers. Forwarded IP headers supplied to Django do not affect the counter.

Demo complex and facility UUIDs are deterministic. Subsequent seed runs can add future dates while preserving existing data. The homepage uses a badminton court photograph by Darakshanehaluddin under CC0. [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Badminton_court_view.jpg)

Vazirmatn is distributed with its SIL Open Font License in `backend/static/brand`.

## Stage 3
A submitted application establishes ownership. An applicant keeps their existing customer permissions and gains a separately scoped management workspace. Moderation records the actor, old and new state, reason, and timestamp in Django Admin history. Rejection and suspension require reasons. Reactivation uses the approval action. Public catalog queries share slot availability rules with the schedule. Facility deactivation preserves all reservations.

## Stage 4 scheduling

Manager writes lock the facility first. Closure writes also lock overlapping slots in primary-key order. A conflicting active claim rejects the entire closure and identifies the affected slots. Otherwise the closure disables overlapping slots. Expired holds do not hide availability. They remain subject to cleanup inside the future booking transaction.

Generation previews up to 31 inclusive calendar days within the next 180 days. A weekly rule uses Tehran local time, 15-minute minimum duration, and an optional gap. Overnight ranges are rejected. Only complete intervals are generated. Applying a preview skips explicitly displayed past, closed, overlapping and duplicate intervals. It atomically writes all remaining candidates and rechecks the preview under the facility lock. Existing slot times are corrected by replacement. PostgreSQL protects the interval and facility of any slot with reservation history, and the existing exclusion constraint prevents enabled overlaps.

## Stage 5 booking

Checkout locks the complex before the facility and slot to serialize approval and suspension with eligibility checks. Subsequent booking operations take the facility, slot, reservation and payment locks in that order. The customer/key uniqueness constraint handles concurrent retries even across different slots. A new checkout expires stale occupancy before checking its signed terms. Snapshots and history remain after cancellation or expiry.

Set `BOOKING_HOLD_SECONDS` to change the default 600-second hold. A hold ends no later than the slot start. The demo provider runs only with Django debug mode and `BOOKING_DEMO_ENABLED=1`. The `expire_booking_holds` command is safe to run repeatedly. Manager collection is available from slot start and records the manager, time and snapshot amount separately from attendance.

## Stage 6 management and reporting

The dashboard scopes complex/facility choices, booking lists, actions, and exports to the owner. The booking list filters by venue, facility, current state, and relative scheduled time. Dashboard totals use all bookings overlapping today, future starts in held/confirmed state, and unexpired holds. The week includes today and the next six Tehran dates. A management closure conflict links to affected reservations for individual review.

Reports use inclusive Tehran calendar dates and half-open instant boundaries. Counts and reservation values include bookings whose scheduled intervals overlap the window, using their current state and full snapshot value once per result. Booked facility-hours count confirmed, completed, and no-show states and clip each interval to the selected window. Enabled hours are the clipped duration of currently enabled slots. Enabled unoccupied hours subtract the duration of enabled slots with active claims, including unexpired holds. This is a report of current schedule and booking state, so later state changes can update prior-period results.

Simulated online receipts use the timestamp of successful payment, in-person receipts use the collection timestamp, and simulated refunds use the refund timestamp. Net recorded receipts equal online receipts plus in-person receipts minus simulated refunds. Completed-service value is based on completed reservations independently of receipts. Reports have a 366-day limit and use no personal data in CSV exports. A platform report requires `bookings.view_platform_report`.

Verified reviews publish immediately when submitted by their customer after a completed slot. The customer can update a published review or permanently withdraw it. Hidden and withdrawn records preserve the one-review-per-reservation rule. A venue owner can maintain one public reply. Hiding requires the platform moderator's view and moderation permissions and logs the actor, timestamp, reason and review. Published aggregates exclude hidden or withdrawn reviews. Booking and payment models remain read-only in Django Admin.

Website role selection uses the authenticated session. Platform superusers may select administrator, manager, or customer. Managers and owners of registered complexes may select manager or customer. A manager context is always ownership-scoped, including for platform superusers. The customer context uses the same account and its own reservations. Session changes leave the persisted role, group membership, and token API permissions intact.

A future online payment return page can call `queue_verified_feedback(request, booking, "online_success")` or use `"failed"` after the backend verifies the provider result and records it. The customer-owned booking page consumes that one-time feedback and uses the same GIFs as the other payment methods. Never queue feedback based on browser query parameters or an unsigned return payload. A server-to-server webhook cannot set the customer session directly. The authenticated return page should read the persisted outcome for that customer and booking after processing completes.

The platform cancellation policy defaults to 100% from 48 hours, 80% from 24 hours, and 50% from 12 hours before slot start. Each threshold is inclusive. Below the last threshold, customers cannot cancel confirmed bookings. Online demo refunds are calculated from the paid amount and rounded down to whole tomans. Unpaid pay-at-venue bookings have no financial refund. Releasing unpaid holds and manager-initiated cancellations follow their existing rules. Legacy reservations keep their original cutoff.

Wallets use a locked balance row and an append-only transaction ledger. Each movement records its amount, idempotent reference and resulting balance. A wallet debit commits with the booking. Authorized administrative adjustments require a reason. Self-service top-up is simulated and available only under the existing debug/demo settings. Refunds for payments already made are credited according to the reservation snapshot. Wallet booking debits are internal credit usage and are excluded from the online and cash receipt totals.
