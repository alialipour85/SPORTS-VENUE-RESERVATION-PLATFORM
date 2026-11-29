from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from apps.bookings.models import BookingClaim, Reservation
from apps.venues.models import Facility

from .models import Closure, TimeSlot


def active_claims(now=None):
    if now is None:
        now = timezone.now()
    return BookingClaim.objects.filter(
        Q(reservation__state__in=[Reservation.State.CONFIRMED, Reservation.State.COMPLETED, Reservation.State.NO_SHOW])
        | Q(reservation__state=Reservation.State.HELD, reservation__hold_expires_at__gt=now)
    )


def available_slots(facility=None, *, now=None):
    now = now or timezone.now()
    closure = Closure.objects.filter(
        facility_id=OuterRef("facility_id"),
        starts_at__lt=OuterRef("ends_at"),
        ends_at__gt=OuterRef("starts_at"),
    )
    active_claim = active_claims(now).filter(slot_id=OuterRef("pk"))
    slots = TimeSlot.objects.filter(
        facility__in=Facility.objects.public(),
        enabled=True, starts_at__gt=now,
    ).filter(~Exists(closure), ~Exists(active_claim))
    return slots.filter(facility=facility) if facility is not None else slots
