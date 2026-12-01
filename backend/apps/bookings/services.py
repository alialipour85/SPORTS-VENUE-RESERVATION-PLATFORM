import hashlib
import json
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.permissions import is_customer, managed_complexes
from apps.payments.models import PaymentAttempt, Refund, VenueCollection
from apps.payments.wallets import charge_booking, refund_booking
from apps.schedules.availability import validate_quote
from apps.schedules.models import TimeSlot
from apps.venues.models import Complex, Facility

from .cancellation import refund_amount, refund_percent
from .models import BookingClaim, Reservation, ReservationTransition

State = Reservation.State
Method = Reservation.PaymentMethod
PaymentState = PaymentAttempt.State


class BookingConflict(ValidationError):
    pass


def demo_enabled():
    return settings.BOOKING_DEMO_ENABLED and (settings.DEBUG or settings.LIVE_DEMO_PAYMENTS_ENABLED)


def transition(booking, state, actor=None, reason=""):
    previous = booking.state
    booking.state = state
    booking.save(update_fields=["state"])
    ReservationTransition.objects.create(reservation=booking, actor=actor, from_state=previous,
                                         to_state=state, reason=reason)


def release(booking, now):
    BookingClaim.objects.filter(reservation=booking, slot_id=booking.slot_id).delete()
    booking.payment_attempts.filter(state=PaymentState.PENDING).update(
        state=PaymentState.CANCELLED, resolved_at=now)


def expire_locked(booking, now):
    if booking.state != State.HELD or booking.hold_expires_at > now:
        return False
    transition(booking, State.EXPIRED, reason="مهلت پرداخت پایان یافت")
    release(booking, now)
    return True


def locked_slot(facility_id, slot_id):
    facility = Facility.objects.select_for_update().get(pk=facility_id)
    return facility, TimeSlot.objects.select_for_update().get(pk=slot_id, facility=facility)


@transaction.atomic
def refresh_expiry(booking):
    if booking.state != State.HELD or booking.hold_expires_at > timezone.now():
        return booking
    locked_slot(booking.slot.facility_id, booking.slot_id)
    booking = Reservation.objects.select_for_update().get(pk=booking.pk)
    expire_locked(booking, timezone.now())
    return booking


def expire_due(queryset=None):
    queryset = Reservation.objects.all() if queryset is None else queryset
    due = queryset.filter(state=State.HELD, hold_expires_at__lte=timezone.now()).select_related("slot")
    for booking in due.iterator(chunk_size=200):
        refresh_expiry(booking)


def checkout(customer, slot_id, quote, method, notes, key):
    if not is_customer(customer):
        raise PermissionDenied
    quote, notes, key = quote.strip(), notes.strip(), key.strip()
    if not key or len(key) > 128 or len(notes) > 250:
        raise ValidationError("شناسهٔ درخواست یا طول یادداشت نامعتبر است.")
    fingerprint = hashlib.sha256(json.dumps([slot_id, quote, method, notes], ensure_ascii=False).encode()).hexdigest()
    existing = Reservation.objects.filter(customer=customer, idempotency_key=key)

    def replay(previous):
        if previous.checkout_fingerprint != fingerprint:
            raise BookingConflict("شناسهٔ درخواست قبلاً برای اطلاعات دیگری استفاده شده است.")
        return refresh_expiry(previous), False

    previous = existing.first()
    if previous:
        return replay(previous)
    if method not in Method.values or (method == Method.DEMO and not demo_enabled()):
        raise ValidationError("روش پرداخت در دسترس نیست.")
    location = TimeSlot.objects.filter(pk=slot_id).values_list("facility_id", "facility__complex_id").first()
    if location is None:
        raise BookingConflict("نوبت در دسترس نیست.")
    try:
        with transaction.atomic():
            venue = Complex.objects.select_for_update().get(pk=location[1])
            facility, slot = locked_slot(location[0], slot_id)
            previous = existing.first()
            if previous:
                return replay(previous)
            now = timezone.now()
            claim = BookingClaim.objects.filter(slot=slot).first()
            if claim:
                expire_locked(Reservation.objects.select_for_update().get(pk=claim.reservation_id), now)
            try:
                if facility.complex_id != venue.pk or BookingClaim.objects.filter(slot=slot).exists():
                    raise ValidationError("نوبت در دسترس نیست.")
                terms = validate_quote(quote, customer, slot, now=now)
            except ValidationError as error:
                unavailable = error
            else:
                held = method == Method.DEMO
                booking = Reservation.objects.create(
                    customer=customer, slot=slot, state=State.HELD if held else State.CONFIRMED,
                    payment_method=method, notes=notes, idempotency_key=key, checkout_fingerprint=fingerprint,
                    complex_id_snapshot=venue.pk, complex_name=venue.name, facility_id_snapshot=facility.pk,
                    facility_name=facility.name, address=venue.address,
                    contact_name=customer.get_full_name(), contact_phone=customer.phone,
                    sport_name=facility.sports.values_list("name", flat=True).order_by("pk").first() or "",
                    starts_at=slot.starts_at, ends_at=slot.ends_at, amount=terms["price"],
                    cancellation_policy=terms["cancellation_policy"],
                    cancellation_cutoff_at=slot.starts_at - timedelta(minutes=terms["cancellation_minutes"]),
                    hold_expires_at=min(slot.starts_at, now + timedelta(seconds=settings.BOOKING_HOLD_SECONDS)) if held else None,
                )
                if method == Method.WALLET:
                    charge_booking(booking)
                BookingClaim.objects.create(slot=slot, reservation=booking)
                ReservationTransition.objects.create(reservation=booking, actor=customer, to_state=booking.state)
                if held:
                    PaymentAttempt.objects.create(reservation=booking, amount=booking.amount)
                return booking, True
    except (Facility.DoesNotExist, TimeSlot.DoesNotExist, Complex.DoesNotExist) as error:
        raise BookingConflict("نوبت در دسترس نیست.") from error
    except IntegrityError:
        previous = existing.first()
        if previous:
            return replay(previous)
        raise
    raise BookingConflict("نوبت در دسترس نیست یا پیشنهاد قیمت اعتبار ندارد.") from unavailable


def permitted_actions(booking, *, manager=False, now=None):
    now = now or timezone.now()
    if manager:
        actions = []
        collected = hasattr(booking, "collection")
        if booking.state in {State.HELD, State.CONFIRMED} and now < booking.starts_at and not collected:
            actions.append("cancel")
        if booking.state == State.CONFIRMED and now >= booking.ends_at:
            actions.extend(("completed", "no_show"))
        if (booking.payment_method == Method.AT_VENUE and booking.state in {State.CONFIRMED, State.COMPLETED}
                and now >= booking.starts_at and not collected):
            actions.append("collect")
        return actions
    if booking.state == State.HELD and now < booking.hold_expires_at:
        return ["cancel", "retry_payment"] if demo_enabled() else ["cancel"]
    if booking.state == State.CONFIRMED and refund_percent(booking, now) is not None and not hasattr(booking, "collection"):
        return ["cancel"]
    return []


def resolve_payment(booking, action, attempt_id, actor, now):
    if not demo_enabled() or booking.payment_method != Method.DEMO:
        raise PermissionDenied
    attempts = booking.payment_attempts.select_for_update()
    if action == "retry_payment" and booking.state == State.HELD:
        if not attempts.filter(state=PaymentState.PENDING).exists():
            PaymentAttempt.objects.create(reservation=booking, amount=booking.amount)
        return
    outcomes = {"success": PaymentState.SUCCEEDED, "failure": PaymentState.FAILED,
                "payment_cancel": PaymentState.CANCELLED}
    attempt = attempts.filter(pk=attempt_id).first()
    if (attempt and action == "success" and attempt.state == PaymentState.SUCCEEDED
            and booking.state == State.CONFIRMED):
        return
    if (action not in outcomes or not attempt or booking.state != State.HELD
            or attempt.state != PaymentState.PENDING or attempt.amount != booking.amount
            or not BookingClaim.objects.filter(slot_id=booking.slot_id, reservation=booking).exists()):
        raise BookingConflict("پرداخت این رزرو قابل انجام نیست.")
    attempt.state = outcomes[action]
    attempt.resolved_at = now
    attempt.save(update_fields=["state", "resolved_at"])
    if action == "success":
        transition(booking, State.CONFIRMED, actor)


@transaction.atomic
def act(actor, booking, action, *, manager=False, reason="", attempt_id=None):
    locked_slot(booking.slot.facility_id, booking.slot_id)
    booking = Reservation.objects.select_for_update().get(pk=booking.pk)
    if manager:
        if not managed_complexes(actor).filter(pk=booking.complex_id_snapshot).exists():
            raise PermissionDenied
    elif booking.customer_id != actor.pk or not is_customer(actor):
        raise PermissionDenied
    now = timezone.now()
    if not manager and action in {"retry_payment", "success", "failure", "payment_cancel"} and not demo_enabled():
        raise PermissionDenied
    if expire_locked(booking, now) or booking.state == State.EXPIRED:
        return booking
    if action == "cancel" and booking.state == State.CANCELLED:
        return booking
    if manager and action == "collect" and hasattr(booking, "collection"):
        return booking
    actions = permitted_actions(booking, manager=manager, now=now)
    if action == "cancel" and action in actions:
        reason = reason.strip()
        if len(reason) > 250 or (manager and not reason):
            raise ValidationError("دلیل لغو را در حداکثر ۲۵۰ نویسه وارد کنید.")
        successful = booking.payment_attempts.select_for_update().filter(state=PaymentState.SUCCEEDED).first()
        percent = 100 if manager or booking.state == State.HELD else refund_percent(booking, now)
        if successful:
            amount = refund_amount(successful.amount, percent)
            if amount:
                Refund.objects.get_or_create(attempt=successful, defaults={"amount": amount})
                refund_booking(booking, amount)
        elif booking.payment_method == Method.WALLET:
            refund_booking(booking, refund_amount(booking.amount, percent))
        transition(booking, State.CANCELLED, actor, reason)
        release(booking, now)
    elif manager and action in actions:
        if action == "collect":
            VenueCollection.objects.get_or_create(reservation=booking, defaults={"recorded_by": actor, "amount": booking.amount})
        else:
            transition(booking, action, actor)
    elif not manager and action in {"retry_payment", "success", "failure", "payment_cancel"}:
        resolve_payment(booking, action, attempt_id, actor, now)
    else:
        raise BookingConflict("این اقدام برای وضعیت فعلی رزرو مجاز نیست.")
    return booking
