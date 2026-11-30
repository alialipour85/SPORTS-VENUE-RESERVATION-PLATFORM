import csv
from datetime import datetime, time, timedelta
from io import StringIO

from django.contrib.admin.models import LogEntry
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.accounts.models import User
from apps.payments.models import PaymentAttempt, Refund, VenueCollection
from apps.reviews.models import Review
from apps.schedules.models import TimeSlot
from apps.schedules.planning import TEHRAN
from apps.venues.models import Complex, Facility

from .models import BookingClaim, Reservation
from .reports import csv_text, summarize


class ManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("panel-owner", role=User.Role.MANAGER)
        cls.foreign = User.objects.create_user("panel-foreign", role=User.Role.MANAGER)
        cls.customer = User.objects.create_user("panel-customer")
        cls.admin = User.objects.create_superuser("panel-admin")
        cls.venue = Complex.objects.create(owner=cls.manager, name=" =2+2", status="approved")
        cls.other_venue = Complex.objects.create(owner=cls.foreign, name="Other", status="approved")
        cls.facility = Facility.objects.create(complex=cls.venue, name="+SUM(1)", capacity=5)
        cls.other_facility = Facility.objects.create(complex=cls.other_venue, name="Other Court", capacity=5)
        cls.day = timezone.localdate() - timedelta(days=4)
        cls.start = datetime.combine(cls.day, time.min, TEHRAN)
        cls.end = cls.start + timedelta(days=1)

        def booking(facility, starts_at, ends_at, state, amount=100, method="at_venue", claim=False):
            venue = facility.complex
            slot = TimeSlot.objects.create(facility=facility, starts_at=starts_at, ends_at=ends_at, price=amount)
            row = Reservation.objects.create(
                customer=cls.customer, slot=slot, state=state, payment_method=method,
                idempotency_key=f"panel-{slot.pk}", checkout_fingerprint="1"*64,
                complex_id_snapshot=venue.pk, complex_name=venue.name, facility_id_snapshot=facility.pk,
                facility_name=facility.name, contact_name="مهمان", contact_phone="09120000000",
                starts_at=starts_at, ends_at=ends_at, amount=amount,
                cancellation_cutoff_at=starts_at-timedelta(hours=2),
            )
            if claim:
                BookingClaim.objects.create(slot=slot, reservation=row)
            return row

        cls.completed = booking(cls.facility, cls.start-timedelta(hours=1), cls.start+timedelta(hours=1),
                                "completed", claim=True)
        cls.no_show = booking(cls.facility, cls.start+timedelta(hours=4), cls.start+timedelta(hours=5),
                              "no_show", 300, claim=True)
        cls.cancelled = booking(cls.facility, cls.start+timedelta(hours=6), cls.start+timedelta(hours=7),
                                "cancelled", 500, "demo")
        cls.future = booking(cls.facility, cls.end+timedelta(days=8), cls.end+timedelta(days=8, hours=1),
                             "confirmed", claim=True)
        cls.foreign_booking = booking(cls.other_facility, cls.start, cls.start+timedelta(hours=1),
                                      "completed", 9000, claim=True)
        TimeSlot.objects.create(facility=cls.facility, starts_at=cls.end-timedelta(hours=1),
                                ends_at=cls.end+timedelta(hours=1), price=50)
        attempt = PaymentAttempt.objects.create(reservation=cls.cancelled, amount=500, state="succeeded",
                                                resolved_at=cls.start+timedelta(hours=3))
        refund = Refund.objects.create(attempt=attempt, amount=500)
        Refund.objects.filter(pk=refund.pk).update(created_at=cls.end)
        collection = VenueCollection.objects.create(reservation=cls.completed, amount=100, recorded_by=cls.manager)
        VenueCollection.objects.filter(pk=collection.pk).update(collected_at=cls.start)

    def test_clipped_hours_state_counts_and_transaction_time(self):
        totals = summarize(Complex.objects.filter(pk=self.venue.pk), self.start, self.end)
        expected = {"booked_hours": 2, "enabled_hours": 4, "available_hours": 2, "reserved_value": 400,
                    "completed_value": 100, "demo_receipts": 500, "cash": 100, "refunds": 0, "net": 600,
                    "confirmed": 0, "completed": 1, "no_show": 1, "cancelled": 1, "expired": 0}
        self.assertEqual(totals, expected)
        tomorrow = summarize(Complex.objects.filter(pk=self.venue.pk), self.end, self.end+timedelta(days=1))
        self.assertEqual((tomorrow["refunds"], tomorrow["net"]), (500, -500))

    def test_manager_pages_export_and_actions_are_scoped(self):
        self.client.force_login(self.manager)
        dashboard = self.client.get(reverse("manager-dashboard"), {"state": "completed"})
        self.assertContains(dashboard, reverse("manager-reservation", args=[self.completed.pk]))
        self.assertNotContains(dashboard, str(self.foreign_booking.pk))
        self.assertNotContains(dashboard, self.completed.contact_phone)
        own = self.client.get(reverse("manager-reservation", args=[self.completed.pk]))
        self.assertContains(own, self.completed.contact_phone)
        foreign = self.client.get(reverse("manager-reservation", args=[self.foreign_booking.pk]))
        self.assertEqual(foreign.status_code, 404)
        future = reverse("manager-booking-action", args=[self.future.pk, "no_show"])
        self.client.post(future)
        self.future.refresh_from_db()
        self.assertEqual(self.future.state, "confirmed")
        foreign_action = reverse("manager-booking-action", args=[self.foreign_booking.pk, "cancel"])
        self.assertEqual(self.client.post(foreign_action, {"reason": "x"}).status_code, 404)

        report = reverse("manager-report")
        period = {"first": self.day.isoformat(), "last": self.day.isoformat(), "format": "csv"}
        self.assertEqual(self.client.get(report, {**period, "complex": self.other_venue.pk}).status_code, 400)
        self.assertEqual(self.client.get(report, {**period, "facility": self.other_facility.pk}).status_code, 400)
        exported = self.client.get(report, {**period, "facility": self.facility.pk})
        self.assertEqual(exported.status_code, 200)
        self.assertTrue(exported.content.startswith(b"\xef\xbb\xbf"))
        table = list(csv.reader(StringIO(exported.content.decode("utf-8-sig"))))
        self.assertEqual(table[1][2:4], ["' =2+2", "'+SUM(1)"])
        self.assertEqual(csv_text("\u200e\t=1"), "'\u200e\t=1")
        self.assertEqual(self.client.get(reverse("admin:platform-report")).status_code, 302)

    def test_platform_admin_generic_booking_changes_are_denied(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("admin:platform-report")).status_code, 200)
        detail = reverse("admin:bookings_reservation_change", args=[self.future.pk])
        self.assertEqual(self.client.get(detail).status_code, 200)
        self.assertEqual(self.client.post(detail, {"state": "cancelled"}).status_code, 403)
        action = reverse("admin:bookings_reservation_changelist")
        self.client.post(action, {"action": "delete_selected", "_selected_action": self.future.pk})
        self.future.refresh_from_db()
        self.assertEqual(self.future.state, "confirmed")
        self.assertTrue(BookingClaim.objects.filter(reservation=self.future).exists())

    def test_maintenance_conflict_links_to_reservation_without_mutating_it(self):
        self.client.force_login(self.manager)
        endpoint = reverse("facility-schedule", args=[self.venue.pk, self.facility.pk])
        day = timezone.localtime(self.future.starts_at).date().isoformat()
        response = self.client.post(endpoint, {"action": "close", "all_day": "on", "date": day, "reason": "تعمیر"})
        self.assertContains(response, reverse("manager-reservation", args=[self.future.pk]))
        self.assertTrue(BookingClaim.objects.filter(reservation=self.future).exists())
        self.assertFalse(self.facility.closures.exists())

    def test_verified_review_api_uniqueness_reply_and_moderation(self):
        token = Token.objects.create(user=self.customer)
        options = {"secure": True, "HTTP_AUTHORIZATION": f"Token {token.key}", "content_type": "application/json"}
        review_url = lambda booking: reverse("api-booking-review", args=[booking.pk])
        for booking in (self.future, self.no_show, self.cancelled):
            self.assertEqual(self.client.put(review_url(booking), {"rating": 5, "comment": "نظر"}, **options).status_code, 400)
        other_token = Token.objects.create(user=self.foreign)
        self.assertNotEqual(other_token.key, token.key)
        self.assertEqual(self.client.get(review_url(self.completed), secure=True,
                         HTTP_AUTHORIZATION=f"Token {other_token.key}").status_code, 403)
        for rating in (5, 4):
            response = self.client.put(review_url(self.completed), {"rating": rating, "comment": "بسیار خوب"}, **options)
            self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Review.objects.count(), 1)
        review = Review.objects.get()
        self.assertEqual(review.rating, 4)
        venue_api = reverse("api-complex-detail", args=[self.venue.pk])
        public = reverse("api-complex-reviews", args=[self.venue.pk])
        self.assertEqual(self.client.get(venue_api).json()["rating_average"], 4.0)
        self.assertEqual(self.client.get(public).json()["count"], 1)
        self.assertNotContains(self.client.get(public), self.customer.username)
        self.client.force_login(self.foreign)
        reply = reverse("manager-review-reply", args=[self.completed.pk])
        self.assertEqual(self.client.post(reply, {"reply": "متشکریم"}).status_code, 404)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(reply, {"reply": "متشکریم", "rating": 1}).status_code, 302)
        self.assertEqual(self.client.get(public).json()["results"][0]["rating"], 4)
        self.assertEqual(self.client.get(public).json()["results"][0]["reply"], "متشکریم")

        self.client.force_login(self.admin)
        hide = reverse("admin:hide-review", args=[review.pk])
        self.assertEqual(self.client.get(reverse("admin:reviews_review_change", args=[review.pk])).status_code, 200)
        self.assertEqual(self.client.post(hide, {"reason": ""}).status_code, 200)
        self.assertEqual(self.client.post(hide, {"reason": "دلیل نمونه"}).status_code, 302)
        self.assertTrue(LogEntry.objects.filter(user=self.admin, object_id=str(review.pk),
                                                 change_message__contains="دلیل نمونه").exists())
        self.assertEqual(self.client.get(public).json()["count"], 0)
        summary = self.client.get(venue_api).json()
        self.assertEqual((summary["review_count"], summary["rating_average"]), (0, None))
        self.assertEqual(self.client.put(review_url(self.completed), {"rating": 5, "comment": "نظر"}, **options).status_code, 400)

    def test_customer_can_permanently_withdraw_own_review(self):
        self.client.force_login(self.customer)
        form = reverse("booking-review", args=[self.completed.pk])
        withdraw = reverse("booking-review-withdraw", args=[self.completed.pk])
        self.assertEqual(self.client.post(form, {"rating": 3, "comment": "متن نظر"}).status_code, 302)
        self.assertEqual(self.client.post(withdraw).status_code, 302)
        self.assertFalse(Review.objects.get().published)
        self.assertEqual(self.client.post(form, {"rating": 5, "comment": "نظر جدید"}).status_code, 403)
