from datetime import time, timedelta
from functools import wraps

from django import forms

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Exists, OuterRef, Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from apps.bookings.models import Reservation
from apps.bookings.payment_feedback import consume_feedback
from apps.schedules.models import TimeSlot
from apps.schedules.planning import local_instant
from apps.schedules.services import active_claims, available_slots
from apps.venues.models import Complex, Facility

from apps.bookings.services import expire_due, permitted_actions

from .permissions import is_complex_manager, managed_complexes, managed_facilities, managed_reservations


def manager_required(view):
    @login_required
    @never_cache
    @require_safe
    @wraps(view)
    def guarded(request, *args, **kwargs):
        if not is_complex_manager(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return guarded


class DashboardFilters(forms.Form):
    complex = forms.ModelChoiceField(Complex.objects.none(), label="مجموعه", required=False)
    facility = forms.ModelChoiceField(Facility.objects.none(), label="فضای ورزشی", required=False)
    state = forms.ChoiceField(label="وضعیت رزرو", choices=[("", "همه")] + Reservation.State.choices, required=False)
    period = forms.ChoiceField(label="زمان رزرو", required=False, choices=[
        ("", "همه"), ("today", "امروز"), ("upcoming", "پیش رو"), ("past", "گذشته"),
    ])

    def __init__(self, *args, complexes, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["complex"].queryset = complexes
        self.fields["facility"].queryset = Facility.objects.filter(complex__in=complexes)

    def clean(self):
        data = super().clean()
        venue, facility = data.get("complex"), data.get("facility")
        if venue and facility and facility.complex_id != venue.pk:
            self.add_error("facility", "فضا باید متعلق به مجموعهٔ انتخاب‌شده باشد.")
        return data


@manager_required
def dashboard(request):
    complexes = managed_complexes(request.user)
    filters = DashboardFilters(request.GET, complexes=complexes)
    if not filters.is_valid():
        return render(request, "manager/dashboard.html", {"filters": filters}, status=400)
    venue = filters.cleaned_data["complex"]
    facility = filters.cleaned_data["facility"]
    if facility and venue is None:
        venue = facility.complex
    scoped = managed_reservations(request.user)
    facilities = managed_facilities(request.user)
    if venue:
        scoped = scoped.filter(complex_id_snapshot=venue.pk)
        facilities = facilities.filter(complex=venue)
    if facility:
        scoped = scoped.filter(facility_id_snapshot=facility.pk)
        facilities = facilities.filter(pk=facility.pk)
    expire_due(scoped)
    now = timezone.now()
    today = timezone.localdate(now)
    start = local_instant(today, time.min)
    tomorrow = local_instant(today + timedelta(days=1), time.min)
    week_end = local_instant(today + timedelta(days=7), time.min)
    today_overlap = Q(starts_at__lt=tomorrow, ends_at__gt=start)
    upcoming = Q(starts_at__gt=now, state__in=("held", "confirmed"))
    summary = scoped.aggregate(
        today=Count("pk", filter=today_overlap),
        upcoming=Count("pk", filter=upcoming),
        held=Count("pk", filter=Q(state="held", hold_expires_at__gt=now)),
    )
    bookings = scoped
    state, period = (filters.cleaned_data[field] for field in ("state", "period"))
    if state:
        bookings = bookings.filter(state=state)
    if period:
        bookings = bookings.filter({
            "today": today_overlap, "upcoming": Q(starts_at__gt=now), "past": Q(ends_at__lte=now),
        }[period])
    page = Paginator(bookings.order_by("-starts_at", "pk"), 15).get_page(request.GET.get("page"))
    claims = active_claims(now).filter(slot_id=OuterRef("pk"))
    schedule = TimeSlot.objects.filter(facility__in=facilities, starts_at__lt=week_end, ends_at__gt=start)
    schedule = schedule.select_related("facility", "facility__complex").annotate(
        held=Exists(claims.filter(reservation__state="held")),
        occupied=Exists(claims),
        confirmed=Exists(claims.filter(reservation__state="confirmed")),
        publicly_available=Exists(available_slots(now=now).filter(pk=OuterRef("pk"))),
    )
    schedule_page = Paginator(schedule, 30).get_page(request.GET.get("schedule_page"))
    return render(request, "manager/dashboard.html", {
        "complexes": complexes, "filters": filters, "venue": venue, "summary": summary,
        "page": page, "schedule_page": schedule_page,
    })


@manager_required
def complex_detail(request, pk):
    complex_ = get_object_or_404(managed_complexes(request.user), pk=pk)
    return render(request, "manager/complex.html", {
        "complex": complex_,
        "facilities": managed_facilities(request.user).filter(complex=complex_),
    })


@manager_required
def facility_detail(request, complex_pk, pk):
    facility = get_object_or_404(
        managed_facilities(request.user).select_related("complex"),
        complex_id=complex_pk, pk=pk,
    )
    return render(request, "manager/facility.html", {"facility": facility})


@manager_required
def reservation_detail(request, pk):
    queryset = managed_reservations(request.user).filter(pk=pk).select_related("collection").prefetch_related("transitions", "payment_attempts")
    expire_due(queryset)
    reservation = get_object_or_404(queryset)
    return render(request, "accounts/reservation.html", {"reservation": reservation, "manager_view": True,
        "actions": permitted_actions(reservation, manager=True),
        "payment_feedback": consume_feedback(request, reservation, manager=True)})
