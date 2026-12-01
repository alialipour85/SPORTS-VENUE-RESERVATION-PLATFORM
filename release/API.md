# VarzeshYar API v1

## Public catalog

These endpoints accept `GET`, `HEAD`, and `OPTIONS`. No credentials are required. Responses use JSON. Detail identifiers are UUIDs. Lists have 12 records per page and accept a one-based `page` parameter. A list response contains `count`, `next`, `previous`, and `results`. Page links retain the requested filters.

| Path | Filters and response |
| --- | --- |
| `/api/v1/complexes/` | Optional `q` performs a case-insensitive partial match on complex name, city, area, or the name or sport of an active facility. Optional `city` performs a case-insensitive exact match. |
| `/api/v1/complexes/{uuid}/` | Returns one complex with its active `facilities`, using the facility schema below. |
| `/api/v1/facilities/` | Lists active facilities across approved, active complexes. |
| `/api/v1/facilities/{uuid}/` | Returns one facility. |
| `/health/` | `GET` and `HEAD`. Shallow process check. Returns `{"status":"ok"}` and has no database dependency. |

Both list routes support `q`, `city`, `area`, `sport`, `amenity`, `min_price`, and `max_price`. City, area, sport and amenity use case-insensitive exact names. Price bounds are inclusive nonnegative integer tomans (up to 18 digits). Malformed bounds yield an empty list. Sport, amenity and price must match the same active facility. The starting price is the lowest matching available upcoming slot price, or null. Disabled slots, closures and active claims are excluded.

**Complex** fields are `id`, `name`, `city`, `area`, `address`, `phone`, `description`, `rules`, `starting_price`, and `images`. The public telephone field is the venue contact number.

**Facility** fields are `id`, `complex_id`, `name`, `description`, `capacity`, `starting_price`, `sports`, `amenities`, and `images`. Capacity is a positive integer for the entire facility. Sports and amenities are arrays of names. In both schemas, each image contains an `image` URL and `alt_text`. List ordering is by name and then UUID.

Only approved, active complexes and their active facilities appear. A hidden resource returns the same response as an unknown UUID. No ownership or customer records are serialized.

## Account endpoints

Send write requests with `Content-Type: application/json`. Account credentials and protected routes require HTTPS. A local developer may opt in to HTTP with both `DJANGO_DEBUG=1` and `MOBILE_AUTH_ALLOW_HTTP=1`. Send `Authorization: Token <token>` on protected routes. Website session cookies do not authenticate these routes. Account and private responses carry `Cache-Control: no-store`.

| Method and path | Authentication | Request and success response |
| --- | --- | --- |
| `POST /api/v1/auth/register/` | Public | Required `username`, `password`, and `password_confirm`. Optional `first_name`, `last_name`, `phone`, and `email`. Returns the account with HTTP 201. |
| `POST /api/v1/auth/login/` | Public | Required `username` and `password`. Returns `{"token":"…","user":{…}}` with HTTP 200. |
| `POST /api/v1/auth/logout/` | Token | Empty body. Revokes the calling token and returns HTTP 204. Browser sessions remain available if their credentials are current. |
| `GET /api/v1/me/` | Token | Returns the authenticated account with HTTP 200. |
| `PATCH /api/v1/me/` | Token | Any subset of `first_name`, `last_name`, `phone`, and `email`. Returns the updated account with HTTP 200. An empty string clears a profile field. |
| `POST /api/v1/me/change-password/` | Token | Required `old_password`, `new_password`, and `new_password_confirm`. Returns HTTP 204. The client must log in again. |

The account object contains integer `id`, `username`, `role`, `first_name`, `last_name`, `phone`, `email`, and integer `wallet_balance` in TOMAN. The role is one of `customer`, `manager`, and `administrator`. Account IDs and usernames are stable via these routes. Request values are strings. Unknown fields, including role, ownership and wallet balance fields inside write requests, return HTTP 400. Contact fields and wallet balance are private to the account. Public registration reserves usernames starting with `_varzeshyar_demo_` for development fixtures. Production rejects their login credentials and mobile tokens.

There is one DRF token per account. A successful mobile login returns the existing active token or issues a new one after revocation. Tokens have no automatic expiry in this version. Website logout, including from Django Admin, revokes the account's mobile token. Changing a password revokes the mobile token and invalidates other Django sessions. A website password change refreshes the current browser session, and an API password change invalidates existing browser sessions on their next authenticated request.

Public login and registration count POST requests per source IP on PostgreSQL. Website and API requests share the same login and registration counters. Login allows 12 submissions and registration allows 5 submissions per five-minute window. HTTP 429 responses carry `Retry-After` in seconds. These application limits are one layer of protection and cannot comprehensively prevent distributed abuse.

## Private read endpoints

All routes in this section require token authentication and accept `GET`, `HEAD`, and `OPTIONS`. Lists accept a one-based `page` and use the same 12-item pagination envelope as the public catalog. Reservation lists order by descending creation time then ID. Manager complex lists order by name then ID. List routes have no other filters.

| Path | Role | Response |
| --- | --- | --- |
| `/api/v1/me/reservations/` | Customer | Reservations belonging to the account, including historical entries for suspended or inactive venues. |
| `/api/v1/me/reservations/{uuid}/` | Customer | One owned reservation with payment attempts, any simulated refund, and any recorded collection. |
| `/api/v1/manager/complexes/` | Manager | Complexes currently owned by the manager, including their moderation and active states. |
| `/api/v1/manager/complexes/{uuid}/` | Manager | One owned complex with `id`, `name`, `city`, `area`, `status`, and `active`. |
| `/api/v1/manager/complexes/{complex_uuid}/facilities/{facility_uuid}/` | Manager | One facility belonging to the stated owned complex, with `id`, `complex_id`, `name`, `active`, and `capacity`. |
| `/api/v1/manager/reservations/` | Manager | Reservations associated with complexes currently owned by the manager. |
| `/api/v1/manager/reservations/{uuid}/` | Manager | One scoped reservation. The response contains the reservation fields below. |

Reservation fields are `id`, `complex_id_snapshot`, `complex_name`, `facility_id_snapshot`, `facility_name`, `address`, `sport_name`, `starts_at`, `ends_at`, `state`, `payment_method`, `amount`, `currency`, `cancellation_cutoff_at`, `hold_expires_at`, and `created_at`. States are `held`, `confirmed`, `expired`, `cancelled`, `completed`, and `no_show`. Payment methods are `at_venue`, `demo`, and `wallet`.

Customer detail adds a `payments` array with `id`, `state`, `amount`, `created_at`, `resolved_at`, and `refund`. Attempt states are `pending`, `succeeded`, `failed`, and `cancelled`. Each `refund` is null or an object with `amount`, `simulated`, and `created_at`. The customer detail's `collection` is null or an object with `amount` and `collected_at`. Dates are ISO 8601 timestamps with offsets. `hold_expires_at` and `resolved_at` may be null. Amounts are integers in `TOMAN`, including the nested payment, refund, and collection amounts.

Complex moderation states are `pending`, `approved`, `rejected`, and `suspended`. A record outside the authenticated actor's scope returns the same 404 as an unknown identifier. An authenticated account with the wrong role for the route receives 403.

## Errors

```json
{"code":"not_found","message":"مورد موردنظر پیدا نشد.","fields":{}}
```

| HTTP status | Code | Scenario |
| --- | --- | --- |
| 400 | `invalid_request` | Invalid input or malformed JSON. Validation issues appear under `fields` when available. |
| 401 | `authentication_required` | No mobile token was supplied to a protected route. |
| 401 | `invalid_credentials` | Username/password authentication failed. |
| 401 | `invalid_token` | The token is invalid or revoked, or its account is inactive. |
| 403 | `https_required` | The request reached an account/private view without HTTPS or explicit local HTTP opt-in. A production HTTP request may first be redirected by HTTPS middleware. |
| 403 | `forbidden` | Account lacks the role or permission for the route. |
| 404 | `not_found` | Unknown, hidden, or out-of-scope record, unmatched API route, or invalid page. |
| 405 | `method_not_allowed` | Unsupported HTTP method. |
| 406 | `not_acceptable` | Response format cannot be negotiated. |
| 415 | `unsupported_media_type` | Credential or profile data was sent with an unsupported content type. |
| 429 | `throttled` | The current login or registration window is full. |


## Facility schedule and checkout quote

| Method and path | Behavior |
| --- | --- |
| `GET /api/v1/facilities/{uuid}/slots/?first=YYYY-MM-DD&last=YYYY-MM-DD` | Public. Inclusive Tehran local dates, up to 31 days, from today through 180 days ahead. Omit both for today, or just `last` for a single day. Results include integer slot ID, ISO 8601 start/end with offset, duration in minutes, price, currency `TOMAN`, bookable flag, and status (`available`, `held`, `occupied`, `disabled`, or `past`). Top-level fields include `server_time` and `timezone`. |
| `POST /api/v1/facilities/{uuid}/slots/{integer}/quote/` | Authenticated customer token. Empty body. Returns signed `quote`, expiry, slot, starts/ends, price, currency, `cancellation_minutes`, and `cancellation_cutoff_at`. Valid for up to 300 seconds and never beyond slot start. Ineligible slots return HTTP 400 and nonpublic facilities return 404. |

Quotes allocate no occupancy. Booking creation must lock facility and slot, expire stale holds and compare the accepted quote with current eligible conditions before allocating a claim. The booking service performs these checks on the server.

## Reservations and demo payment

All mutation endpoints use customer or manager tokens as appropriate and accept JSON. Reservation IDs and attempt IDs are UUIDs.

| Method and path | Payload and result |
| --- | --- |
| `GET /api/v1/bookings/?key={key}` | Customer token. Looks up the authenticated customer's reservation by checkout key and returns its current detail, including lazy hold expiry. Returns 404 if the customer has no booking with that key. |
| `POST /api/v1/bookings/` | `slot_id`, signed `quote`, `method` (`at_venue`, `demo`, or `wallet`), customer-scoped `key` (1–128 characters), optional `notes` (up to 250 characters). HTTP 201 for a new reservation, 200 for an identical retry, 409 for a conflict or stale quote. |
| `POST /api/v1/me/reservations/{id}/{action}/` | Actions `cancel`, `retry_payment`, `success`, `failure`, `payment_cancel`. Pass `attempt_id` for the last three actions. |
| `POST /api/v1/manager/reservations/{id}/{action}/` | Actions `cancel` (requires `reason`), `completed`, `no_show`, and `collect`. |

Booking responses contain snapshot fields, current `state`, `actions`, `server_time`, `hold_expires_at`, and `collection_state`. Detail responses include a transition timeline. Customer detail also contains payment attempts and refunds. An action that encounters an expired hold returns its expired state. Demo payment actions return 404 outside development or when disabled. They simulate payment outcomes and move no money.

## Verified reviews

| Method and path | Behavior |
| --- | --- |
| `GET /api/v1/complexes/{uuid}/reviews/?page=1` | Paginated published reviews for a public complex, newest first. Returns rating, comment, time and optional venue reply. Customer identity and reservation IDs are private. |
| `GET /api/v1/me/reservations/{uuid}/review/` | Customer token. Returns the customer's own review, including its publication state and any moderation reason. |
| `PUT /api/v1/me/reservations/{uuid}/review/` | Customer token. Create or edit one review for a completed reservation after slot end. JSON fields are `rating` (1–5) and `comment` (1–1500 characters). |
| `DELETE /api/v1/me/reservations/{uuid}/review/` | Customer token. Withdraw the published review permanently from public display. The underlying record is retained. |

Public complex and facility responses include `review_count` and `rating_average`. The average is null when there are no published eligible reviews. The manager reservation detail also includes `contact_name`, `contact_phone`, `payment_status`, `collection`, and `timeline`. Contact values are saved at checkout and are blank on older bookings without snapshots.

New quotes include `payment_methods`, with `demo` present only when the demo provider is enabled. Quotes and authenticated account responses include the caller’s `wallet_balance` as an integer in TOMAN. A quoted balance is informational. Checkout verifies the balance again when debiting the wallet. Quotes and reservation responses include a `cancellation_policy` list with minimum hours and refund percentage pairs. Changing the policy invalidates outstanding quotes. An existing reservation continues to use the policy saved when booked.

Checkout also accepts the `wallet` payment method. The wallet debit and confirmed booking commit together. Insufficient balance returns HTTP 400 without creating a reservation. Eligible demo and wallet refunds credit the customer wallet.
