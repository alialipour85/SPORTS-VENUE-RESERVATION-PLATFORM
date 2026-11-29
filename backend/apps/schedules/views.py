from hashlib import sha256

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods

from apps.accounts.permissions import is_customer, managed_facilities
from apps.venues.models import Facility

from .availability import issue_quote
from .forms import ClosureForm, PriceForm, RuleForm, SlotForm
from .models import WeeklyAvailabilityRule
from .planning import apply_plan, close, plan, update_slot


@login_required
@require_http_methods(["GET", "POST"])
def schedule(request, complex_pk, pk):
    facility = get_object_or_404(managed_facilities(request.user), complex_id=complex_pk, pk=pk)
    data = request.POST if request.method == "POST" else None
    action = request.POST.get("action")
    rule = RuleForm(data if action in {"preview", "generate"} else None)
    closure = ClosureForm(data if action == "close" else None)
    slot = SlotForm(data if action == "slot" else None)
    rows, digest = [], None
    if rule.is_bound and rule.is_valid():
        values = rule.cleaned_data
        rows = plan(facility, values["intervals"])
        digest = sha256(repr((facility.pk, values["price"], rows)).encode()).hexdigest()
        if action == "generate":
            try:
                if digest != data.get("preview"):
                    raise ValidationError("پیش‌نمایش تغییر کرده است. دوباره بررسی کنید.")
                with transaction.atomic():
                    apply_plan(facility, values["intervals"], values["price"], rows)
                    WeeklyAvailabilityRule.objects.get_or_create(
                        facility=facility, weekday=values["weekday"], start_time=values["opens"],
                        end_time=values["closes"], slot_minutes=values["duration"],
                        gap_minutes=values["gap"], price=values["price"], enabled=True,
                    )
                return redirect(request.path)
            except ValidationError as error:
                rule.add_error(None, error)
    if slot.is_bound and slot.is_valid():
        values = slot.cleaned_data
        try:
            preview = plan(facility, values["intervals"])
            if preview[0][2] != "قابل ثبت":
                raise ValidationError(preview[0][2])
            apply_plan(facility, values["intervals"], values["price"], preview)
            return redirect(request.path)
        except ValidationError as error:
            slot.add_error(None, error)
    if closure.is_bound and closure.is_valid():
        try:
            close(facility, *closure.cleaned_data["intervals"][0], closure.cleaned_data["reason"])
            return redirect(request.path)
        except ValidationError as error:
            closure.add_error(None, error)
    return render(request, "manager/schedule.html", {
        "facility": facility, "rule": rule, "slot": slot, "closure": closure, "rows": rows,
        "digest": digest, "slots": facility.slots.filter(starts_at__gt=timezone.now())[:100],
        "closures": facility.closures.filter(ends_at__gt=timezone.now()).order_by("starts_at")[:50],
    })


@login_required
@require_http_methods(["GET", "POST"])
def slot_edit(request, complex_pk, pk, slot_pk):
    facility = get_object_or_404(managed_facilities(request.user), complex_id=complex_pk, pk=pk)
    slot = get_object_or_404(facility.slots, pk=slot_pk)
    form = PriceForm(request.POST if request.method == "POST" else None, initial={"price": slot.price})
    if form.is_valid():
        try:
            update_slot(facility, slot.pk, **form.cleaned_data)
            return redirect("facility-schedule", complex_pk=complex_pk, pk=pk)
        except ValidationError as error:
            form.add_error(None, error)
    return render(request, "venues/form.html", {"title": "قیمت یا غیرفعال‌سازی بازه", "form": form})

@login_required
@never_cache
@require_POST
def web_quote(request, pk, slot_pk):
    if not is_customer(request.user):
        raise PermissionDenied
    facility = get_object_or_404(Facility.objects.public(), pk=pk)
    try:
        quote = issue_quote(request.user, facility, slot_pk)
    except ValidationError as error:
        return render(request, "venues/quote.html", {"facility": facility, "error": error.messages[0]}, status=409)
    return render(request, "venues/quote.html", {"facility": facility, "quote": quote})
