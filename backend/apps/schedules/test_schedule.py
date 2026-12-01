from concurrent.futures import ThreadPoolExecutor
from threading import Event
from datetime import date, time, timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, connections, transaction
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.accounts.models import User
from apps.bookings.models import BookingClaim, Reservation
from apps.venues.models import Complex, Facility

from .availability import issue_quote, slot_cards, validate_quote
from .forms import RuleForm
from .models import TimeSlot
from .planning import apply_plan, close, local_instant, plan, update_slot


class ScheduleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("schedule-customer")
        self.complex = Complex.objects.create(owner=self.user, name="Venue", status=Complex.Status.APPROVED)
        self.facility = Facility.objects.create(complex=self.complex, name="A", capacity=4)
        self.day = timezone.localdate() + timedelta(days=1)
        self.start = local_instant(self.day, time(8))
        self.end = self.start + timedelta(hours=1)

    def make_slot(self, start, end, facility=None):
        return TimeSlot.objects.create(facility=facility or self.facility, starts_at=start, ends_at=end, price=120)

    def test_postgresql_exclusion_adjacency_and_separate_facilities(self):
        self.make_slot(self.start, self.end)
        self.make_slot(self.end, self.end + timedelta(hours=1))
        another = Facility.objects.create(complex=self.complex, name="B", capacity=4)
        self.make_slot(self.start, self.end, another)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_slot(self.start + timedelta(minutes=1), self.end)

    def test_generation_preview_duplicates_and_local_boundary(self):
        self.assertEqual(local_instant(date(2026, 1, 1), time.min).utcoffset(), timedelta(hours=3, minutes=30))
        data = {"first": self.day, "last": self.day, "weekday": self.day.weekday(), "opens": "08:00",
                "closes": "10:20", "duration": 60, "gap": 15, "price": 120}
        self.assertFalse(RuleForm({**data, "closes": "01:00"}).is_valid())
        form = RuleForm(data)
        self.assertTrue(form.is_valid(), form.errors)
        intervals = form.cleaned_data["intervals"]
        self.assertEqual(len(intervals), 2)
        self.assertEqual(intervals[1][0].time(), time(9, 15))
        self.assertEqual(len(apply_plan(self.facility, intervals, 120, plan(self.facility, intervals))), 2)
        self.assertEqual(apply_plan(self.facility, intervals, 120, plan(self.facility, intervals)), [])

    def test_manager_preview_and_customer_quote_routes(self):
        other = User.objects.create_user("outside")
        manager_url = reverse("facility-schedule", args=[self.complex.pk, self.facility.pk])
        self.client.force_login(other)
        self.assertEqual(self.client.get(manager_url).status_code, 404)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.get(manager_url).status_code, 200)
        values = {"first": self.day.isoformat(), "last": self.day.isoformat(),
                  "weekday": self.day.weekday(), "opens": "08:00", "closes": "09:00",
                  "duration": 60, "price": 120}
        self.assertEqual(client.post(manager_url, values).status_code, 403)
        values["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
        preview = client.post(manager_url, {**values, "action": "preview"})
        self.assertContains(preview, "قابل ثبت")
        self.assertFalse(self.facility.slots.exists())
        self.assertEqual(client.post(manager_url, {**values, "action": "generate",
                                                   "preview": preview.context["digest"]}).status_code, 302)
        slot = self.facility.slots.get()
        web_url = reverse("web-slot-quote", args=[self.facility.pk, slot.pk])
        self.assertContains(client.post(web_url, values), "نوبت انتخاب‌شده")
        api_url = reverse("facility-quote", args=[self.facility.pk, slot.pk])
        self.assertEqual(self.client.post(api_url, secure=True).status_code, 401)
        token = Token.objects.create(user=self.user)
        response = self.client.post(api_url, secure=True, HTTP_AUTHORIZATION=f"Token {token.key}")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(BookingClaim.objects.filter(slot=slot).exists())

    def test_closed_slot_claims_and_quote_validation(self):
        slot = self.make_slot(self.start, self.end)
        quote = issue_quote(self.user, self.facility, slot.pk)
        self.assertEqual(validate_quote(quote["quote"], self.user, slot)["price"], 120)
        with self.assertRaises(ValidationError):
            validate_quote(quote["quote"] + "x", self.user, slot)
        booking = Reservation.objects.create(
            customer=self.user, slot=slot, state=Reservation.State.HELD,
            payment_method=Reservation.PaymentMethod.DEMO, idempotency_key="schedule",
            checkout_fingerprint="a"*64, complex_id_snapshot=self.complex.pk, complex_name=self.complex.name,
            facility_id_snapshot=self.facility.pk, facility_name=self.facility.name, starts_at=self.start,
            ends_at=self.end, amount=120, cancellation_cutoff_at=self.start-timedelta(hours=2),
            hold_expires_at=timezone.now()+timedelta(minutes=5),
        )
        BookingClaim.objects.create(slot=slot, reservation=booking)
        cards = lambda: list(slot_cards(self.facility, self.day, self.day, timezone.now()))
        self.assertEqual(cards()[0]["status"], "held")
        with self.assertRaises(ValidationError):
            close(self.facility, self.start, self.end, "Maintenance")
        with self.assertRaises(ValidationError):
            update_slot(self.facility, slot.pk, 200, True)
        booking.hold_expires_at = timezone.now()-timedelta(minutes=1)
        booking.save(update_fields=["hold_expires_at"])
        self.assertTrue(cards()[0]["bookable"])
        update_slot(self.facility, slot.pk, 200, False)
        slot.refresh_from_db()
        booking.refresh_from_db()
        self.assertEqual((booking.amount, slot.starts_at, slot.ends_at), (120, self.start, self.end))
        with self.assertRaises(ValidationError):
            validate_quote(quote["quote"], self.user, slot)
        booking.state = Reservation.State.CANCELLED
        booking.save(update_fields=["state"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            TimeSlot.objects.filter(pk=slot.pk).update(ends_at=self.end + timedelta(minutes=5))
        close(self.facility, self.start, self.end, "Maintenance")
        self.assertEqual(cards()[0]["status"], "disabled")
        response = self.client.get(reverse("facility-slots", args=[self.facility.pk]), {"first": self.day.isoformat()})
        self.assertEqual(response.json()["results"][0]["status"], "disabled")
        self.assertEqual(self.client.get(reverse("facility-slots", args=[self.facility.pk]),
                                         {"first": "2000-01-01"}).status_code, 400)


class ConcurrentScheduleTests(TransactionTestCase):
    def test_distinct_facilities_do_not_wait_on_each_others_schedule_lock(self):
        user = User.objects.create_user("concurrent-owner")
        venue = Complex.objects.create(owner=user, name="Venue")
        first = Facility.objects.create(complex=venue, name="First", capacity=4)
        second = Facility.objects.create(complex=venue, name="Second", capacity=4)
        start = timezone.now() + timedelta(days=1)
        intervals = [(start, start + timedelta(hours=1))]
        locked, finished = Event(), Event()

        def write_first():
            try:
                with transaction.atomic():
                    apply_plan(first, intervals, 100, plan(first, intervals))
                    locked.set()
                    if not finished.wait(7):
                        raise AssertionError("The independent facility did not finish.")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as workers:
            future = workers.submit(write_first)
            try:
                self.assertTrue(locked.wait(7))
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute("SET LOCAL lock_timeout = '3s'")
                    self.assertEqual(len(apply_plan(second, intervals, 100, plan(second, intervals))), 1)
            finally:
                finished.set()
            future.result(timeout=8)
        self.assertEqual(TimeSlot.objects.count(), 2)
