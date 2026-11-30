from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html
from django.db import models

from .persian_dates import persian_date

from apps.accounts.permissions import (
    can_oversee, visible_collections, visible_payments, visible_refunds, visible_reservations,
)
from apps.bookings.models import BookingClaim, CancellationPolicy, Reservation, ReservationTransition
from apps.payments.models import PaymentAttempt, Refund, VenueCollection
from apps.reviews.forms import HideForm
from apps.reviews.models import Review
from apps.reviews.services import can_moderate, hide_review
from apps.schedules.models import Closure, TimeSlot, WeeklyAvailabilityRule


def date_column(field):
    @admin.display(description=field.verbose_name, ordering=field.name, empty_value="—")
    def display(obj):
        return persian_date(getattr(obj, field.name)) or None

    display.__name__ = f"persian_{field.name}"
    return display


class ReadOnlyAdmin(admin.ModelAdmin):
    actions = None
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
    Closure, WeeklyAvailabilityRule,
], ReadOnlyAdmin)


@admin.register(Review)
class ReviewAdmin(ReadOnlyAdmin):
    list_display = ("id", "rating", "published", "created_at")
    list_filter = ("published", "rating")

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if obj and obj.published and can_moderate(request.user):
            return (*fields, self.hide_link)
        return fields

    @admin.display(description="مدیریت انتشار")
    def hide_link(self, obj):
        return format_html('<a href="{}">پنهان‌سازی با ثبت دلیل</a>',
                           reverse("admin:hide-review", args=[obj.pk]))

    def get_urls(self):
        return [path("<int:pk>/hide/", self.admin_site.admin_view(self.hide_view), name="hide-review")] + super().get_urls()

    def hide_view(self, request, pk):
        if not can_moderate(request.user):
            raise PermissionDenied
        review = get_object_or_404(Review, pk=pk, published=True)
        form = HideForm(request.POST if request.method == "POST" else None)
        if form.is_valid():
            try:
                hide_review(request.user, review, form.cleaned_data["reason"])
            except ValidationError as error:
                form.add_error(None, error)
            else:
                return redirect("admin:reviews_review_change", review.pk)
        return render(request, "venues/form.html", {"form": form, "title": "پنهان‌سازی نظر"})


@admin.register(CancellationPolicy)
class CancellationPolicyAdmin(admin.ModelAdmin):
    actions = None

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not CancellationPolicy.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
