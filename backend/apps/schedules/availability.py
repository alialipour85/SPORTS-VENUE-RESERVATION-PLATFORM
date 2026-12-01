from datetime import time, timedelta
from math import ceil

from django.core import signing
from django.core.exceptions import ValidationError
from django.db.models import Exists, OuterRef
from django.utils import timezone

from apps.bookings.cancellation import current_policy
from apps.bookings.models import Reservation

from .models import Closure
from .planning import TEHRAN, local_instant
from .services import active_claims, available_slots

QUOTE_SECONDS = 300
QUOTE_SALT = "schedules.checkout.v1"


def slot_cards(facility, first, last, now):
    claims = active_claims(now).filter(slot_id=OuterRef("pk"))
    closures = Closure.objects.filter(facility=facility, starts_at__lt=OuterRef("ends_at"),
                                      ends_at__gt=OuterRef("starts_at"))
    slots = facility.slots.filter(
        starts_at__gte=local_instant(first, time.min),
        starts_at__lt=local_instant(last + timedelta(days=1), time.min),
    ).annotate(
        held=Exists(claims.filter(reservation__state=Reservation.State.HELD)),
        occupied=Exists(claims), closed=Exists(closures),
    )
    for slot in slots:
        status = ("past" if slot.starts_at <= now else "disabled" if not slot.enabled or slot.closed
                  else "held" if slot.held else "occupied" if slot.occupied else "available")
        yield {"id": slot.pk, "starts_at": slot.starts_at.astimezone(TEHRAN),
               "ends_at": slot.ends_at.astimezone(TEHRAN), "price": slot.price, "currency": "TOMAN",
               "duration_minutes": ceil((slot.ends_at - slot.starts_at).total_seconds() / 60),
               "status": status, "bookable": status == "available"}


def quote_payload(user, slot):
    policy = current_policy()
    return {"user": str(user.pk), "slot": slot.pk, "price": slot.price, "currency": "TOMAN",
            "starts_at": slot.starts_at.timestamp(), "ends_at": slot.ends_at.timestamp(),
            "cancellation_minutes": policy[-1]["hours"] * 60, "cancellation_policy": policy}


def issue_quote(user, facility, slot_id):
    now = timezone.now()
    slot = available_slots(facility, now=now).filter(pk=slot_id).first()
    if slot is None:
        raise ValidationError("این بازه قابل رزرو نیست.")
    expires = min(slot.starts_at, now + timedelta(seconds=QUOTE_SECONDS))
    payload = {**quote_payload(user, slot), "expires": expires.timestamp()}
    return {"quote": signing.dumps(payload, salt=QUOTE_SALT), "expires_at": expires,
            "starts_at": slot.starts_at.astimezone(TEHRAN), "ends_at": slot.ends_at.astimezone(TEHRAN),
            "cancellation_cutoff_at": slot.starts_at - timedelta(minutes=payload["cancellation_minutes"]),
            "duration_minutes": ceil((slot.ends_at - slot.starts_at).total_seconds() / 60),
            "slot": slot.pk, "price": slot.price, "currency": "TOMAN",
            "cancellation_minutes": payload["cancellation_minutes"],
            "cancellation_policy": payload["cancellation_policy"]}


def validate_quote(token, user, slot, *, now=None):
    now = now or timezone.now()
    try:
        payload = signing.loads(token, salt=QUOTE_SALT, max_age=QUOTE_SECONDS)
        expires = payload.pop("expires")
    except (signing.BadSignature, KeyError, TypeError) as error:
        raise ValidationError("پیشنهاد قیمت نامعتبر یا منقضی است.") from error
    if (expires <= now.timestamp() or payload != quote_payload(user, slot)
            or not available_slots(now=now).filter(pk=slot.pk).exists()):
        raise ValidationError("شرایط رزرو تغییر کرده است. دوباره بازه را انتخاب کنید.")
    return payload
