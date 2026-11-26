from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import BookingClaim, Reservation
from apps.venues.models import Complex, Facility

from .models import Closure, TimeSlot
from .services import available_slots


class ScheduleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        owner = User.objects.create_user("owner", role=User.Role.MANAGER)
        cls.customer = User.objects.create_user("customer")
        cls.complex = Complex.objects.create(owner=owner, name="Sample", status=Complex.Status.APPROVED)
        cls.facility = Facility.objects.create(complex=cls.complex, name="Court A", capacity=4)
        cls.other_facility = Facility.objects.create(complex=cls.complex, name="Court B", capacity=4)

    def slot(self, start, end, *, facility=None, enabled=True):
        return TimeSlot.objects.create(
            facility=facility or self.facility, starts_at=start, ends_at=end, price=200_000, enabled=enabled,
        )

    def test_postgres_excludes_only_overlapping_enabled_slots_on_same_facility(self):
        start = timezone.now()
        hour = timedelta(hours=1)
        self.slot(start, start + hour)
        self.slot(start + hour, start + 2 * hour)
        simultaneous = self.slot(start, start + hour, facility=self.other_facility)
        self.assertIsNotNone(simultaneous.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.slot(start + hour / 2, start + 2 * hour)
        disabled = self.slot(start, start + hour, enabled=False)
        with self.assertRaises(IntegrityError), transaction.atomic():
            TimeSlot.objects.filter(pk=disabled.pk).update(enabled=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.slot(start, start)

    def test_visibility_checks_start_closure_and_active_hold_boundaries(self):
        now = timezone.now()
        hour = timedelta(hours=1)
        self.slot(now, now + hour)
        held = self.slot(now + hour, now + 2 * hour)
        free = self.slot(now + 2 * hour, now + 3 * hour)
        closed = self.slot(now + 3 * hour, now + 4 * hour)
        self.slot(now + 4 * hour, now + 5 * hour, enabled=False)
        Closure.objects.create(facility=self.facility, starts_at=closed.starts_at, ends_at=closed.ends_at, reason="Maintenance")
        reservation = Reservation.objects.create(
            slot=held, customer=self.customer, state=Reservation.State.HELD,
            payment_method=Reservation.PaymentMethod.DEMO, idempotency_key="test-key",
            checkout_fingerprint="a" * 64, complex_id_snapshot=self.complex.pk,
            complex_name=self.complex.name, facility_id_snapshot=self.facility.pk, facility_name=self.facility.name,
            address=self.complex.address, starts_at=held.starts_at, ends_at=held.ends_at,
            amount=held.price, cancellation_cutoff_at=held.starts_at - 2 * hour,
            hold_expires_at=now + timedelta(minutes=10),
        )
        BookingClaim.objects.create(slot=held, reservation=reservation)
        self.assertEqual(list(available_slots(self.facility, now=now)), [free])
        self.assertEqual(list(available_slots(self.facility, now=reservation.hold_expires_at)), [held, free])
        Complex.objects.filter(pk=self.complex.pk).update(status=Complex.Status.SUSPENDED)
        self.assertEqual(list(available_slots(self.facility, now=now)), [])
