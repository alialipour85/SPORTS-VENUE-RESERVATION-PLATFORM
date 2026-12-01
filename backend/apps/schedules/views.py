from hashlib import sha256
from uuid import uuid4

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods

from apps.accounts.permissions import is_customer, managed_facilities, managed_reservations
from apps.bookings.forms import CheckoutForm
from apps.payments.wallets import wallet_balance
from apps.venues.models import Facility

from .availability import issue_quote
from .forms import ClosureForm, PriceForm, RuleForm, SlotForm
from .models import WeeklyAvailabilityRule
from .planning import ClosureConflict, apply_plan, close, plan, update_slot


@login_required
@require_http_methods(["GET", "POST"])
def schedule(request, complex_pk, pk):
    facility = get_object_or_404(managed_facilities(request.user), complex_id=complex_pk, pk=pk)
    data = request.POST if request.method == "POST" else None
    action = request.POST.get("action")
    saved_rules = facility.weekly_rules.filter(enabled=True).order_by("weekday", "start_time", "pk")
    selected_rule = request.GET.get("rule", "")
    initial = {}
    if request.method == "GET" and selected_rule.isascii() and selected_rule.isdecimal() and len(selected_rule) <= 18:
        saved = get_object_or_404(saved_rules, pk=selected_rule)
        initial = {
            "weekday": saved.weekday, "opens": saved.start_time, "closes": saved.end_time,
            "duration": saved.slot_minutes, "gap": saved.gap_minutes, "price": saved.price,
        }
    rule = RuleForm(data if action in {"preview", "generate"} else None, initial=initial)
    conflicts = []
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
        except ClosureConflict as error:
            conflicts = managed_reservations(request.user).filter(pk__in=error.reservation_ids).order_by("starts_at")
            closure.add_error(None, error)
        except ValidationError as error:
            closure.add_error(None, error)
    return render(request, "manager/schedule.html", {
        "facility": facility, "rule": rule, "slot": slot, "closure": closure, "rows": rows,
        "digest": digest, "saved_rules": saved_rules, "conflicts": conflicts, "slots": facility.slots.filter(starts_at__gt=timezone.now())[:100],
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
        selected_day = facility.slots.filter(pk=slot_pk).values_list("starts_at", flat=True).first()
        return render(request, "venues/quote.html", {
            "facility": facility, "selected_day": selected_day,
            "error": f"{error.messages[0]} به زمان‌بندی برگردید و نوبت دیگری را انتخاب کنید.",
        }, status=409)
    draft = request.session.get("checkout_draft", {})
    initial = {"slot_id": slot_pk, "quote": quote["quote"], "key": uuid4().hex}
    if draft.get("facility") == str(facility.pk):
        initial.update(draft["fields"])
    form = CheckoutForm(initial=initial)
    return render(request, "venues/quote.html", {"facility": facility, "quote": quote, "form": form,
                  "selected_day": quote["starts_at"], "wallet_amount": wallet_balance(request.user)})
