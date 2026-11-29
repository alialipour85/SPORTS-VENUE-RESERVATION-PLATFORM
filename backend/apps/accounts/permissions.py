from django.db.models import Prefetch

from apps.bookings.models import Reservation
from apps.payments.models import PaymentAttempt, Refund, VenueCollection
from apps.venues.models import Complex, Facility

from .models import User


def is_customer(user):
    return user.is_authenticated and user.role == User.Role.CUSTOMER and user.has_perm(
        "accounts.access_customer_area"
    )


def is_complex_manager(user):
    return user.is_authenticated and (
        (user.role == User.Role.MANAGER and user.has_perm("accounts.access_manager_dashboard"))
        or user.complexes.exists()
    )


def managed_complexes(user):
    if is_complex_manager(user):
        return Complex.objects.filter(owner=user)
    return Complex.objects.none()


def managed_facilities(user):
    return Facility.objects.filter(complex__in=managed_complexes(user))


def can_oversee(user, model):
    if not user.is_authenticated or user.role != User.Role.ADMINISTRATOR or not user.is_staff:
        return False
    meta = model._meta
    return user.has_perm(f"{meta.app_label}.view_{meta.model_name}")


def managed_reservations(user):
    return Reservation.objects.filter(complex_id_snapshot__in=managed_complexes(user).values("pk"))


def visible_reservations(user):
    if is_customer(user):
        return Reservation.objects.filter(customer=user)
    if can_oversee(user, Reservation):
        return Reservation.objects.all()
    if is_complex_manager(user):
        return managed_reservations(user)
    return Reservation.objects.none()


def visible_payments(user):
    if is_customer(user):
        return PaymentAttempt.objects.filter(reservation__in=visible_reservations(user))
    if can_oversee(user, PaymentAttempt):
        return PaymentAttempt.objects.all()
    return PaymentAttempt.objects.none()


def visible_refunds(user):
    if is_customer(user):
        return Refund.objects.filter(attempt__in=visible_payments(user))
    if can_oversee(user, Refund):
        return Refund.objects.all()
    return Refund.objects.none()


def visible_collections(user):
    if is_customer(user):
        return VenueCollection.objects.filter(reservation__in=visible_reservations(user))
    if can_oversee(user, VenueCollection):
        return VenueCollection.objects.all()
    return VenueCollection.objects.none()


def customer_reservation_details(user):
    if not is_customer(user):
        return Reservation.objects.none()
    payments = visible_payments(user).order_by("created_at", "pk").prefetch_related(
        Prefetch("refund", queryset=visible_refunds(user), to_attr="visible_refund")
    )
    return visible_reservations(user).prefetch_related(
        Prefetch("payment_attempts", queryset=payments, to_attr="visible_payments"),
        Prefetch("collection", queryset=visible_collections(user), to_attr="visible_collection"),
    )
