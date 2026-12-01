# University demonstration (8 minutes)

Before presenting, run `migrate` and `seed_demo --with-accounts` in development with a locally chosen demo password. Install the Android APK and run `adb reverse tcp:8000 tcp:8000`. Keep separate browser sessions for the administrator and sample manager. The sample owner is `_varzeshyar_demo_owner` and the sample customer is `_varzeshyar_demo_customer`.

| Time | Show |
| --- | --- |
| 0–1 min | Explain the difference between a sports complex and one exclusive facility. Open the public directory and filter by city or sport. |
| 1–3 min | Register a fresh customer on Android. Open an approved facility, choose a future slot and confirm pay-at-venue. Show the authoritative price and booking in My Bookings. |
| 3–4 min | In the owner’s dashboard, locate the same reservation, inspect the saved price, and show that payment remains due. For collection and attendance, open a seeded past booking where the action is available. |
| 4–6 min | Select another free slot at least 12 hours from now. Start demo payment, simulate failure, retry on the same hold, then simulate success. Cancel before the cutoff and show the recorded refund and wallet balance. |
| 6–7 min | Use the sample customer’s seeded completed booking to submit a verified review, then find it on the public complex page. |
| 7–8 min | Open the administrator’s application queue and reservation report. Show that manager filters are ownership-scoped. Point to the PostgreSQL race tests for the concurrency demonstration. |

Rerun the seed before presenting to keep future dates current. If a slot is already occupied because of practice, choose a different free slot.
