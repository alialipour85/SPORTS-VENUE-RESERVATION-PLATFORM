from django.contrib import admin
from django.db import models

from .persian_dates import persian_date

from apps.accounts.permissions import (
    can_oversee, visible_collections, visible_payments, visible_refunds, visible_reservations,
)
from apps.bookings.models import BookingClaim, Reservation, ReservationTransition
from apps.payments.models import PaymentAttempt, Refund, VenueCollection
from apps.reviews.models import Review
from apps.schedules.models import Closure, TimeSlot, WeeklyAvailabilityRule


def date_column(field):
    @admin.display(description=field.verbose_name, ordering=field.name, empty_value="—")
    def display(obj):
        return persian_date(getattr(obj, field.name)) or None

    display.__name__ = f"persian_{field.name}"
    return display


class ReadOnlyAdmin(admin.ModelAdmin):
    def get_list_display(self, request):
        columns = {field.name: date_column(field) for field in self.model._meta.fields
                   if isinstance(field, models.DateField)}
        return tuple(columns.get(name, name) for name in super().get_list_display(request))

    def get_exclude(self, request, obj=None):
        return [field.name for field in self.model._meta.fields if isinstance(field, models.DateField)]

    def get_readonly_fields(self, request, obj=None):
        return tuple(date_column(field) for field in self.model._meta.fields if isinstance(field, models.DateField))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class OversightAdmin(ReadOnlyAdmin):
    def has_view_permission(self, request, obj=None):
        return can_oversee(request.user, self.model)


@admin.register(TimeSlot)
class SlotAdmin(ReadOnlyAdmin):
    list_display = ("facility", "starts_at", "ends_at", "price", "enabled")
    list_filter = ("enabled",)
    search_fields = ("facility__name",)


@admin.register(Reservation)
class ReservationAdmin(OversightAdmin):
    list_display = ("id", "customer", "facility_name", "starts_at", "state", "amount")
    list_filter = ("state", "payment_method")
    search_fields = ("id", "customer__username", "facility_name")

    def get_queryset(self, request):
        return visible_reservations(request.user)


@admin.register(PaymentAttempt)
class PaymentAttemptAdmin(OversightAdmin):
    list_display = ("id", "reservation", "state", "amount", "created_at")
    list_filter = ("state",)

    def get_queryset(self, request):
        return visible_payments(request.user).select_related("reservation")


@admin.register(Refund)
class RefundAdmin(OversightAdmin):
    list_display = ("attempt", "amount", "simulated", "created_at")

    def get_queryset(self, request):
        return visible_refunds(request.user).select_related("attempt")


@admin.register(VenueCollection)
class VenueCollectionAdmin(OversightAdmin):
    list_display = ("reservation", "amount", "collected_at")

    def get_queryset(self, request):
        return visible_collections(request.user).select_related("reservation")


admin.site.register([
    BookingClaim, ReservationTransition,
    Closure, WeeklyAvailabilityRule, Review,
], ReadOnlyAdmin)
