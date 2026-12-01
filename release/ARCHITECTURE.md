# Architecture

Django templates and the Flutter customer app share Django REST and domain services. The website uses session authentication and CSRF-protected POST actions. Flutter uses one revocable DRF token per account with Android encrypted storage. Role switching is scoped to the website session. Token permissions derive from the persisted account and object ownership. PostgreSQL owns transactional booking and ledger state.

```mermaid
erDiagram
    USER ||--o{ COMPLEX : owns
    COMPLEX ||--o{ FACILITY : contains
    FACILITY ||--o{ TIME_SLOT : schedules
    FACILITY ||--o{ CLOSURE : blocks
    TIME_SLOT ||--o{ RESERVATION : historical_bookings
    USER ||--o{ RESERVATION : books
    TIME_SLOT ||--o| BOOKING_CLAIM : occupancy
    RESERVATION ||--o| BOOKING_CLAIM : holds
    RESERVATION ||--o{ PAYMENT_ATTEMPT : attempts
    PAYMENT_ATTEMPT ||--o| REFUND : refunds
    RESERVATION ||--o| VENUE_COLLECTION : receipts
    RESERVATION ||--o| REVIEW : verifies
    RESERVATION ||--o{ RESERVATION_TRANSITION : records
    USER ||--o| WALLET : balance
    WALLET ||--o{ WALLET_ENTRY : ledger
```

- `venues` owns moderation, public visibility and discovery. `schedules` manages availability, quotes, weekly rules, closures and time slots. `bookings` owns transitions, expiry, checkout, snapshots, occupancy and reporting. `payments` owns attempts, refunds, collections and the wallet ledger. `reviews` scopes verified reviews to eligible reservations. The Flutter repository calls `/api/v1/` and shares the same server rules with website forms.
- PostgreSQL rejects overlapping enabled half-open intervals `[start, end)` per facility with `btree_gist`. Disabled intervals do not participate. Adjacent intervals and simultaneous intervals in different facilities are valid. A database trigger protects referenced slot times and facility identity.
- A slot and a reservation each have at most one claim. Checkout serializes on complex, facility and slot. The common mutation path locks facility, slots in primary-key order when there are several, reservation, payment attempts, then wallet rows where applicable. Closure changes and slot generation serialize on the facility. Checkout expires stale holds before validating price, visibility and the signed quote.
- Reservations preserve complex, facility, address, interval, amount and cancellation policy snapshots. Cancelled and expired reservations release the claim; completed and no-show bookings may retain it for history. Customer/idempotency-key uniqueness and a normalized fingerprint resolve retries. The wallet purchase and reservation commit together.

```mermaid
stateDiagram-v2
    [*] --> Held: demo checkout
    [*] --> Confirmed: pay at venue or wallet
    Held --> Confirmed: verified success
    Held --> Expired: hold deadline
    Held --> Cancelled: cancellation
    Confirmed --> Cancelled: eligible cancellation
    Confirmed --> Completed: manager after end
    Confirmed --> NoShow: manager after end
```

```mermaid
stateDiagram-v2
    [*] --> Pending: new payment attempt
    Pending --> Succeeded: verified attempt and claim
    Pending --> Failed: demo failure
    Pending --> Cancelled: cancellation or expiry
    Failed --> Pending: new attempt on original hold
    Cancelled --> Pending: new attempt only while hold remains open
```

Refunds are separate, unique per successful refunded attempt. Pay-at-venue collection is separate from attendance and recorded once. [Implementation decisions](../docs/DECISIONS.md)
