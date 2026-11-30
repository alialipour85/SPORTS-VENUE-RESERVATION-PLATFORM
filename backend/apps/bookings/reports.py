import csv
import unicodedata
from datetime import date, datetime, time, timedelta

from django import forms
from django.core.exceptions import PermissionDenied
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Greatest, Least
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from apps.accounts.permissions import is_complex_manager, is_platform_administrator, managed_complexes
from apps.core.persian_dates import PersianDateField, persian_date
from apps.payments.models import PaymentAttempt, Refund, VenueCollection
from apps.schedules.models import TimeSlot
from apps.schedules.planning import TEHRAN
from apps.schedules.services import active_claims
from apps.venues.models import Complex, Facility

from .models import Reservation

BOOKED = (Reservation.State.CONFIRMED, Reservation.State.COMPLETED, Reservation.State.NO_SHOW)
LABELS = {
    "confirmed": "رزرو تأییدشده", "completed": "رزرو انجام‌شده", "no_show": "عدم حضور",
    "cancelled": "لغوشده", "expired": "منقضی‌شده", "booked_hours": "ساعت رزروشده",
    "enabled_hours": "ساعت نوبت فعال", "available_hours": "ساعت نوبت فعال بدون اشغال",
    "reserved_value": "ارزش رزروشده (تومان)", "completed_value": "ارزش خدمات انجام‌شده (تومان)",
    "demo_receipts": "پرداخت آنلاین آزمایشی (تومان)", "cash": "دریافت در محل (تومان)",
    "refunds": "بازپرداخت آزمایشی (تومان)", "net": "خالص دریافت‌های ثبت‌شده (تومان)",
}


class ReportForm(forms.Form):
    first = PersianDateField(label="از تاریخ")
    last = PersianDateField(label="تا تاریخ")
    complex = forms.ModelChoiceField(Complex.objects.none(), label="مجموعه", required=False)
    facility = forms.ModelChoiceField(Facility.objects.none(), label="فضا", required=False)

    def __init__(self, *args, complexes, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["complex"].queryset = complexes
        self.fields["facility"].queryset = Facility.objects.filter(complex__in=complexes).select_related("complex")

    def clean(self):
        data = super().clean()
        first, last = data.get("first"), data.get("last")
        venue, facility = data.get("complex"), data.get("facility")
        if first and last and (first < date(1900, 1, 1) or last < first or (last - first).days >= 366 or last.year >= 9999):
            self.add_error("last", "بازه‌ای معتبر با حداکثر ۳۶۶ روز وارد کنید.")
        if venue and facility and facility.complex_id != venue.pk:
            self.add_error("facility", "فضا باید متعلق به مجموعهٔ انتخاب‌شده باشد.")
        return data


def clipped_hours(queryset, start, end):
    duration = queryset.aggregate(value=Sum(Least(F("ends_at"), end) - Greatest(F("starts_at"), start)))["value"]
    return (duration or timedelta()).total_seconds() / 3600


def summarize(complexes, start, end, facility=None):
    reservations = Reservation.objects.filter(complex_id_snapshot__in=complexes.values("pk"))
    slots = TimeSlot.objects.filter(facility__complex__in=complexes, enabled=True)
    if facility:
        reservations = reservations.filter(facility_id_snapshot=facility.pk)
        slots = slots.filter(facility=facility)
    overlap = {"starts_at__lt": end, "ends_at__gt": start}
    scheduled = reservations.filter(**overlap)
    slots = slots.filter(**overlap)
    booked = scheduled.filter(state__in=BOOKED)
    states = ("confirmed", "completed", "no_show", "cancelled", "expired")
    totals = scheduled.aggregate(
        **{state: Count("pk", filter=Q(state=state)) for state in states},
        reserved_value=Sum("amount", filter=Q(state__in=BOOKED), default=0),
        completed_value=Sum("amount", filter=Q(state="completed"), default=0),
    )
    receipts = PaymentAttempt.objects.filter(reservation__in=reservations, state=PaymentAttempt.State.SUCCEEDED,
                                            resolved_at__gte=start, resolved_at__lt=end)
    collections = VenueCollection.objects.filter(reservation__in=reservations, collected_at__gte=start,
                                                 collected_at__lt=end)
    refunds = Refund.objects.filter(attempt__reservation__in=reservations, simulated=True,
                                   created_at__gte=start, created_at__lt=end)
    totals["booked_hours"] = clipped_hours(booked, start, end)
    totals["enabled_hours"] = clipped_hours(slots, start, end)
    occupied = slots.filter(pk__in=active_claims().values("slot_id"))
    totals["available_hours"] = max(0, totals["enabled_hours"] - clipped_hours(occupied, start, end))
    for key, queryset in (("demo_receipts", receipts), ("cash", collections), ("refunds", refunds)):
        totals[key] = queryset.aggregate(value=Sum("amount", default=0))["value"]
    totals["net"] = totals["demo_receipts"] + totals["cash"] - totals["refunds"]
    return totals


def csv_text(value):
    text = str(value)
    stripped = "".join(char for char in text if unicodedata.category(char) != "Cf")
    if (stripped.lstrip().startswith(("=", "+", "-", "@"))
            or stripped.startswith(("\t", "\r", "\n"))):
        return "'" + text
    return text


@never_cache
@require_safe
def report(request, platform=False):
    if platform:
        user = request.user
        if not (is_platform_administrator(user) and user.has_perm("bookings.view_platform_report")):
            raise PermissionDenied
        complexes = Complex.objects.all()
    else:
        if not is_complex_manager(request.user):
            raise PermissionDenied
        complexes = managed_complexes(request.user)
    today = timezone.localdate()
    params = request.GET.copy()
    params.setdefault("first", today - timedelta(days=6))
    params.setdefault("last", today)
    form = ReportForm(params, complexes=complexes)
    metrics = []
    if form.is_valid():
        first, last, venue, facility = (form.cleaned_data[key] for key in ("first", "last", "complex", "facility"))
        if facility and not venue:
            venue = facility.complex
        scope = complexes.filter(pk=venue.pk) if venue else complexes
        start = datetime.combine(first, time.min, TEHRAN)
        end = datetime.combine(last + timedelta(days=1), time.min, TEHRAN)
        totals = summarize(scope, start, end, facility)
        metrics = [(label, round(totals[key], 4)) for key, label in LABELS.items()]
        if request.GET.get("format") == "csv":
            response = HttpResponse("\ufeff", content_type="text/csv; charset=utf-8",
                                    headers={"Content-Disposition": 'attachment; filename="venue-report.csv"'})
            writer = csv.writer(response)
            writer.writerow(("از تاریخ شمسی", "تا تاریخ شمسی", "مجموعه", "فضا", "شاخص", "مقدار"))
            dimensions = (persian_date(first, "input"), persian_date(last, "input"),
                          csv_text(venue or "همه"), csv_text(facility or "همه"))
            writer.writerows((*dimensions, label, value) for label, value in metrics)
            return response
    return render(request, "manager/report.html", {"form": form, "metrics": metrics, "platform": platform},
                  status=400 if form.errors else 200)
