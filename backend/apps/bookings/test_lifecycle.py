from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4
from unittest.mock import patch

from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connections, transaction
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.accounts.models import User
from apps.payments.models import Refund, VenueCollection, WalletEntry
from apps.payments.wallets import post_entry, wallet_balance
from apps.schedules.availability import issue_quote
from apps.schedules.models import TimeSlot
from apps.venues.models import Complex, Facility

from .cancellation import refund_percent
from .models import BookingClaim, CancellationPolicy, Reservation
from .services import BookingConflict, act, checkout, expire_due

AT_VENUE = Reservation.PaymentMethod.AT_VENUE
DEMO = Reservation.PaymentMethod.DEMO


@override_settings(DEBUG=True, BOOKING_DEMO_ENABLED=True)
class BookingLifecycleTests(TransactionTestCase):
    def setUp(self):
        group, _ = Group.objects.get_or_create(name="Customers")
        group.permissions.add(Permission.objects.get(content_type__app_label="accounts",
                                                     codename="access_customer_area"))
        self.customer = User.objects.create_user("customer")
        self.other = User.objects.create_user("other")
        self.manager = User.objects.create_user("owner")
        self.venue = Complex.objects.create(owner=self.manager, name="Venue", status="approved")
        self.facility = Facility.objects.create(complex=self.venue, name="Court", capacity=4)
        start = timezone.now() + timedelta(days=1)
        self.slot = TimeSlot.objects.create(facility=self.facility, starts_at=start,
                                            ends_at=start + timedelta(hours=1), price=500)
        self.quotes = {user.pk: issue_quote(user, self.facility, self.slot.pk)["quote"]
                       for user in (self.customer, self.other)}

    def reserve(self, user, key, method=AT_VENUE):
        return checkout(user, self.slot.pk, self.quotes[user.pk], method, "", key)

    def race(self, *operations):
        gate = Barrier(len(operations))

        def invoke(operation):
            try:
                gate.wait(timeout=8)
                return operation()
            except BookingConflict:
                return "conflict"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(operations)) as pool:
            futures = [pool.submit(invoke, operation) for operation in operations]
            return [task.result(timeout=15) for task in futures]

    def test_competing_customers_and_cancellation_then_rebooking(self):
        results = self.race(lambda: self.reserve(self.customer, "a"), lambda: self.reserve(self.other, "a"))
        self.assertEqual(results.count("conflict"), 1)
        booking, _ = next(result for result in results if result != "conflict")
        winner = booking.customer
        loser = self.other if winner.pk == self.customer.pk else self.customer
        act(winner, booking, "cancel")
        new, _ = self.reserve(loser, "a")
        self.assertNotEqual(booking.pk, new.pk)
        self.assertEqual(BookingClaim.objects.get().reservation_id, new.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            BookingClaim.objects.create(slot=self.slot, reservation=booking)

    def test_identical_retries_and_different_payload(self):
        one, two = self.race(lambda: self.reserve(self.customer, "same"), lambda: self.reserve(self.customer, "same"))
        self.assertEqual(one[0].pk, two[0].pk)
        self.assertEqual({one[1], two[1]}, {True, False})
        with self.assertRaises(BookingConflict):
            self.reserve(self.customer, "same", DEMO)
        self.assertEqual(Reservation.objects.count(), 1)

    def test_demo_failure_retry_and_late_callback_after_rebooking(self):
        booking, _ = self.reserve(self.customer, "demo", DEMO)
        first = booking.payment_attempts.get()
        act(self.customer, booking, "failure", attempt_id=first.pk)
        act(self.customer, booking, "retry_payment")
        second = booking.payment_attempts.get(state="pending")
        booking.refresh_from_db()
        original_expiry = booking.hold_expires_at
        self.assertGreater(original_expiry, second.created_at)
        Reservation.objects.filter(pk=booking.pk).update(hold_expires_at=timezone.now())
        new, _ = self.reserve(self.other, "fresh")
        result = act(self.customer, booking, "success", attempt_id=second.pk)
        self.assertEqual(result.state, "expired")
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((first.state, second.state), ("failed", "cancelled"))
        self.assertEqual(BookingClaim.objects.get().reservation_id, new.pk)
        for _ in range(2):
            call_command("expire_booking_holds")
        self.assertEqual(booking.transitions.filter(to_state="expired").count(), 1)

    def test_cancel_races_success_and_refunds_once(self):
        booking, _ = self.reserve(self.customer, "race", DEMO)
        attempt = booking.payment_attempts.get()
        self.race(lambda: act(self.customer, booking, "cancel"),
                  lambda: act(self.customer, booking, "success", attempt_id=attempt.pk))
        act(self.customer, booking, "cancel")
        booking.refresh_from_db()
        attempt.refresh_from_db()
        self.assertEqual(booking.state, "cancelled")
        self.assertEqual(Refund.objects.count(), int(attempt.state == "succeeded"))
        self.assertFalse(BookingClaim.objects.exists())

    def test_success_races_expiry_at_deadline(self):
        booking, _ = self.reserve(self.customer, "deadline", DEMO)
        attempt = booking.payment_attempts.get()
        Reservation.objects.filter(pk=booking.pk).update(hold_expires_at=timezone.now())
        self.race(expire_due, lambda: act(self.customer, booking, "success", attempt_id=attempt.pk))
        booking.refresh_from_db()
        attempt.refresh_from_db()
        self.assertEqual((booking.state, attempt.state), ("expired", "cancelled"))
        self.assertEqual(booking.transitions.filter(to_state="expired").count(), 1)

    def test_cancellation_tiers_are_snapshotted_and_partial_refunds_are_exact(self):
        booking, _ = self.reserve(self.customer, "tiered", DEMO)
        attempt = booking.payment_attempts.get()
        act(self.customer, booking, "success", attempt_id=attempt.pk)
        CancellationPolicy.objects.update_or_create(pk=1, defaults={"last_percent": 10})
        self.assertEqual([refund_percent(booking, booking.starts_at - timedelta(hours=hours))
                          for hours in (48, 24, 12, 11)], [100, 80, 50, None])
        with patch("apps.bookings.services.timezone.now", return_value=booking.cancellation_cutoff_at):
            act(self.customer, booking, "cancel")
            act(self.customer, booking, "cancel")
        self.assertEqual(Refund.objects.get().amount, 250)
        self.assertEqual(wallet_balance(self.customer), 250)
        self.assertFalse(BookingClaim.objects.filter(reservation=booking).exists())

    def test_changed_policy_requires_a_fresh_quote(self):
        CancellationPolicy.objects.update_or_create(pk=1, defaults={"middle_percent": 70})
        with self.assertRaises(BookingConflict):
            self.reserve(self.customer, "old")
        self.quotes[self.customer.pk] = issue_quote(self.customer, self.facility, self.slot.pk)["quote"]
        new, _ = self.reserve(self.customer, "new")
        self.assertEqual(new.cancellation_policy[1]["percent"], 70)

    def test_cutoff_snapshot_and_explicit_collection(self):
        booking, _ = self.reserve(self.customer, "venue")
        with patch("apps.bookings.services.timezone.now", return_value=booking.cancellation_cutoff_at + timedelta(microseconds=1)):
            with self.assertRaises(BookingConflict):
                act(self.customer, booking, "cancel")
        TimeSlot.objects.filter(pk=self.slot.pk).update(price=950)
        Complex.objects.filter(pk=self.venue.pk).update(name="Renamed venue", address="New address")
        Facility.objects.filter(pk=self.facility.pk).update(name="Renamed facility")
        with patch("apps.bookings.services.timezone.now", return_value=booking.ends_at):
            act(self.manager, booking, "completed", manager=True)
            self.assertFalse(VenueCollection.objects.exists())
            for _ in range(2):
                act(self.manager, booking, "collect", manager=True)
        booking.refresh_from_db()
        self.assertEqual((booking.state, booking.amount, booking.starts_at),
                         ("completed", 500, self.slot.starts_at))
        self.assertEqual((booking.complex_name, booking.facility_name, booking.address),
                         (self.venue.name, self.facility.name, self.venue.address))
        collection = VenueCollection.objects.get()
        self.assertEqual((collection.amount, collection.recorded_by), (500, self.manager))

    def test_pay_at_venue_api_checkout_and_replay(self):
        token = Token.objects.create(user=self.customer)
        url = reverse("api-checkout")
        data = {"slot_id": self.slot.pk, "key": "pay-at-venue", "quote": self.quotes[self.customer.pk],
                "method": AT_VENUE, "notes": "  گروه چهار نفره  "}
        headers = {"secure": True, "HTTP_AUTHORIZATION": f"Token {token.key}", "content_type": "application/json"}
        response = self.client.post(url, data, **headers)
        self.assertEqual(response.status_code, 201, response.content)
        result = response.json()
        self.assertEqual((result["state"], result["collection_state"], result["amount"], result["notes"]),
                         ("confirmed", "due", 500, "گروه چهار نفره"))
        self.assertIn("server_time", result)
        lookup = self.client.get(url, {"key": data["key"]}, secure=True,
                                 HTTP_AUTHORIZATION=f"Token {token.key}")
        self.assertEqual((lookup.status_code, lookup.json()["id"]), (200, result["id"]))
        other_token = Token.objects.create(user=self.other)
        self.assertEqual(self.client.get(url, {"key": data["key"]}, secure=True,
                         HTTP_AUTHORIZATION=f"Token {other_token.key}").status_code, 404)
        self.client.force_login(self.manager)
        listing = self.client.get(reverse("manager-dashboard"))
        self.assertContains(listing, result["id"])
        replay = self.client.post(url, {**data, "notes": "گروه چهار نفره"}, **headers)
        self.assertEqual((replay.status_code, replay.json()["id"]), (200, result["id"]))
        conflict = self.client.post(url, {**data, "notes": "changed"}, **headers)
        self.assertEqual((conflict.status_code, conflict.json()["code"]), (409, "booking_conflict"))

    def test_registered_customer_checkout_collection_completion_and_review(self):
        credentials = {"username": "handover-customer", "password": "Lime-Willow-Stadium-493"}
        options = {"secure": True, "content_type": "application/json"}
        signup = self.client.post(reverse("api-register"), {
            **credentials, "password_confirm": credentials["password"],
        }, **options)
        self.assertEqual(signup.status_code, 201)
        login = self.client.post(reverse("api-login"), credentials, **options)
        self.assertEqual(login.status_code, 200)
        options["HTTP_AUTHORIZATION"] = f"Token {login.json()['token']}"
        self.assertEqual(self.client.get(reverse("api-complex-detail", args=[self.venue.pk])).status_code, 200)
        quote = self.client.post(reverse("facility-quote", args=[self.facility.pk, self.slot.pk]), {}, **options)
        self.assertEqual(quote.status_code, 200)
        result = self.client.post(reverse("api-checkout"), {
            "slot_id": self.slot.pk, "quote": quote.json()["quote"], "key": "handover", "method": AT_VENUE,
        }, **options)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["collection_state"], "due")
        booking = Reservation.objects.get(pk=result.json()["id"])
        with patch("apps.bookings.services.timezone.now", return_value=booking.ends_at):
            act(self.manager, booking, "collect", manager=True)
            act(self.manager, booking, "completed", manager=True)
            review = self.client.put(reverse("api-booking-review", args=[booking.pk]), {
                "rating": 5, "comment": "سانس تأییدشده",
            }, **options)
            self.assertEqual(review.status_code, 200)
            self.assertEqual(self.client.get(reverse("api-complex-reviews", args=[self.venue.pk])).json()["count"], 1)
        self.assertEqual(VenueCollection.objects.get(reservation=booking).amount, booking.amount)

    def test_web_payment_animation_shows_only_after_success(self):
        booking, _ = self.reserve(self.customer, "celebration", DEMO)
        self.client.force_login(self.customer)
        detail = reverse("booking-detail", args=[booking.pk])
        pending = booking.payment_attempts.get()
        self.assertNotContains(self.client.get(detail), "payment-celebration.gif")
        failure = reverse("booking-action", args=[booking.pk, "failure"])
        failed = self.client.post(failure, {"attempt_id": pending.pk}, follow=True)
        self.assertContains(failed, "payment-failure.gif", count=1)
        self.assertNotContains(failed, "payment-celebration.gif")
        self.client.post(reverse("booking-action", args=[booking.pk, "retry_payment"]))
        retry = booking.payment_attempts.get(state="pending")
        success = reverse("booking-action", args=[booking.pk, "success"])
        self.assertContains(self.client.post(success, {"attempt_id": retry.pk}, follow=True),
                            "payment-celebration.gif", count=1)
        self.assertNotContains(self.client.get(detail), "payment-celebration.gif")

    def test_wallet_payment_and_partial_refund_are_posted_once(self):
        post_entry(self.customer, kind=WalletEntry.Kind.DEMO_TOPUP, delta=700, reference="seed")
        booking, _ = self.reserve(self.customer, "wallet-booking", "wallet")
        replay, created = self.reserve(self.customer, "wallet-booking", "wallet")
        self.assertEqual((booking.pk, replay.pk, created, wallet_balance(self.customer)),
                         (booking.pk, booking.pk, False, 200))
        with patch("apps.bookings.services.timezone.now", return_value=booking.starts_at-timedelta(hours=12)):
            act(self.customer, booking, "cancel")
            act(self.customer, booking, "cancel")
        self.assertEqual(wallet_balance(self.customer), 450)
        self.assertEqual(booking.wallet_entries.filter(kind="refund").get().delta, 250)
        self.assertFalse(BookingClaim.objects.filter(reservation=booking).exists())

    def test_mobile_profile_and_quote_return_only_the_callers_wallet_balance(self):
        post_entry(self.customer, kind=WalletEntry.Kind.DEMO_TOPUP, delta=700, reference="seed")
        quote_url = reverse("facility-quote", args=[self.facility.pk, self.slot.pk])
        for user, balance in ((self.customer, 700), (self.other, 0)):
            token = Token.objects.create(user=user)
            headers = {"secure": True, "HTTP_AUTHORIZATION": f"Token {token.key}"}
            profile = self.client.get("/api/v1/me/", **headers)
            quote = self.client.post(quote_url, {}, content_type="application/json", **headers)
            self.assertEqual((profile.status_code, quote.status_code), (200, 200))
            self.assertEqual(profile.json()["wallet_balance"], balance)
            self.assertEqual(quote.json()["wallet_balance"], balance)

    def test_two_concurrent_wallet_purchases_cannot_overspend(self):
        post_entry(self.customer, kind=WalletEntry.Kind.DEMO_TOPUP, delta=500, reference="seed")
        venue = Complex.objects.create(owner=self.manager, name="Separate Venue", status="approved")
        facility = Facility.objects.create(complex=venue, name="Other Court", capacity=4)
        slot = TimeSlot.objects.create(facility=facility, starts_at=self.slot.starts_at,
                                       ends_at=self.slot.ends_at, price=500)
        quote = issue_quote(self.customer, facility, slot.pk)["quote"]

        def attempt(slot_id, signed_quote, key):
            try:
                return checkout(self.customer, slot_id, signed_quote, "wallet", "", key)
            except ValidationError as error:
                if "موجودی کیف پول کافی نیست" not in str(error):
                    raise
                return "insufficient"

        results = self.race(lambda: attempt(self.slot.pk, self.quotes[self.customer.pk], "wallet-a"),
                            lambda: attempt(slot.pk, quote, "wallet-b"))
        self.assertEqual(results.count("insufficient"), 1)
        self.assertEqual(wallet_balance(self.customer), 0)
        self.assertEqual(Reservation.objects.count(), 1)
        self.assertEqual(BookingClaim.objects.count(), 1)

    def test_insufficient_wallet_rolls_back_booking_and_claim(self):
        with self.assertRaisesMessage(ValidationError, "موجودی کیف پول کافی نیست"):
            self.reserve(self.customer, "insufficient", "wallet")
        self.assertFalse(Reservation.objects.exists())
        self.assertFalse(BookingClaim.objects.exists())
        self.assertFalse(WalletEntry.objects.exists())

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False, LIVE_DEMO_PAYMENTS_ENABLED=True)
    def test_wallet_topup_permissions_admin_adjustment_and_late_cancel_label(self):
        self.client.force_login(self.customer)
        wallet = reverse("wallet")
        payload = {"key": str(uuid4()), "amount": 1000}
        with override_settings(LIVE_DEMO_PAYMENTS_ENABLED=False):
            self.assertEqual(self.client.post(wallet, payload).status_code, 404)
        for _ in range(2):
            self.assertEqual(self.client.post(wallet, payload).status_code, 302)
        self.assertEqual(wallet_balance(self.customer), 1000)
        booking, _ = self.reserve(self.customer, "blocked", "wallet")
        detail = reverse("booking-detail", args=[booking.pk])
        with patch("apps.bookings.services.timezone.now", return_value=booking.starts_at-timedelta(hours=11)):
            response = self.client.get(detail)
            self.assertContains(response, 'type="button" disabled>لغو رزرو')
            self.assertContains(response, "کمتر از 12 ساعت")
        admin = User.objects.create_superuser("wallet-admin")
        admin_wallet = reverse("admin:adjust-wallet", args=[self.customer.pk])
        self.assertEqual(self.client.get(admin_wallet).status_code, 302)
        self.client.force_login(admin)
        self.assertEqual(self.client.get(admin_wallet).status_code, 200)
        self.assertContains(self.client.get(reverse("admin:accounts_user_change", args=[self.customer.pk])),
                            admin_wallet)
        details = {"key": str(uuid4()), "amount": 100, "direction": "debit", "reason": "اصلاح آزمایشی"}
        for _ in range(2):
            self.assertEqual(self.client.post(admin_wallet, details).status_code, 302)
        self.assertEqual(wallet_balance(self.customer), 400)
        entry = WalletEntry.objects.get(kind="adjustment")
        self.assertEqual((entry.actor_id, entry.reason), (admin.pk, details["reason"]))

    def test_cash_collection_shows_success_animation(self):
        booking, _ = self.reserve(self.customer, "cash-animation")
        self.client.force_login(self.manager)
        detail = reverse("manager-reservation", args=[booking.pk])
        self.assertNotContains(self.client.get(detail), "payment-celebration.gif")
        collect = reverse("manager-booking-action", args=[booking.pk, "collect"])
        with patch("apps.bookings.services.timezone.now", return_value=booking.starts_at):
            response = self.client.post(collect, follow=True)
        self.assertContains(response, "payment-celebration.gif", count=1)
        self.assertContains(response, "دریافت وجه ثبت شد")
        self.assertNotContains(self.client.get(detail), "payment-celebration.gif")

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False, LIVE_DEMO_PAYMENTS_ENABLED=True)
    def test_authenticated_web_and_demo_api(self):
        self.client.force_login(self.customer)
        form = {"slot_id": self.slot.pk, "key": "web", "quote": self.quotes[self.customer.pk], "method": DEMO}
        response = self.client.post(reverse("booking-confirm"), form)
        booking = Reservation.objects.get()
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get(response.url), "پرداخت موفق آزمایشی")
        api = reverse("api-booking-action", args=[booking.pk, "success"])
        data = {"attempt_id": str(booking.payment_attempts.get().pk)}
        for user, expected in ((self.other, 404), (self.customer, 200), (self.customer, 200)):
            token, _ = Token.objects.get_or_create(user=user)
            response = self.client.post(api, data, content_type="application/json", secure=True, HTTP_AUTHORIZATION=f"Token {token.key}")
            self.assertEqual(response.status_code, expected, response.content)
        self.assertEqual(response.json()["state"], "confirmed")
        self.assertEqual(response.json()["timeline"][-1]["to_state"], "confirmed")
        with override_settings(LIVE_DEMO_PAYMENTS_ENABLED=False):
            self.assertEqual(self.client.post(api, data, content_type="application/json", secure=True, HTTP_AUTHORIZATION=f"Token {token.key}").status_code, 404)
        self.assertEqual(self.client.post(reverse("booking-action", args=[booking.pk, "cancel"])).status_code, 302)
        self.assertEqual(Refund.objects.count(), 1)
