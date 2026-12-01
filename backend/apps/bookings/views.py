from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from apps.accounts.permissions import is_customer, managed_reservations
from apps.bookings.models import Reservation
from apps.payments.wallets import wallet_balance
from apps.schedules.availability import issue_quote
from apps.schedules.models import TimeSlot
from apps.venues.models import Facility

from .forms import ActionForm, CheckoutForm
from .payment_feedback import record_feedback
from .services import BookingConflict, act, checkout, demo_enabled

PAYMENT_ACTIONS = {"retry_payment", "success", "failure", "payment_cancel"}
CUSTOMER_ACTIONS = {"cancel", *PAYMENT_ACTIONS}
MANAGER_ACTIONS = {"cancel", "completed", "no_show", "collect"}


@login_required
@never_cache
@require_POST
@sensitive_post_parameters("quote")
def confirm(request):
    if not is_customer(request.user):
        raise PermissionDenied
    form = CheckoutForm(request.POST)
    status = 400
    if form.is_valid():
        try:
            booking, _ = checkout(request.user, **form.cleaned_data)
            if booking.payment_method == Reservation.PaymentMethod.WALLET and booking.state == Reservation.State.CONFIRMED:
                record_feedback(request, booking, "wallet", None)
            request.session.pop("checkout_draft", None)
            return redirect("booking-detail", pk=booking.pk)
        except ValidationError as error:
            form.add_error(None, error)
            status = 409 if isinstance(error, BookingConflict) else 400
    errors = form.errors
    slot_id = form.cleaned_data.get("slot_id")
    slot = None
    if slot_id:
        slot = TimeSlot.objects.filter(pk=slot_id, facility__in=Facility.objects.public()).select_related("facility").first()
    facility = slot.facility if slot else None
    context = {"errors": errors, "facility": facility, "selected_day": slot.starts_at if slot else None}
    if facility:
        draft = {key: form.cleaned_data[key] for key in ("method", "notes") if key in form.cleaned_data}
        request.session["checkout_draft"] = {"facility": str(facility.pk), "fields": draft}
        try:
            quote = issue_quote(request.user, facility, slot_id)
        except ValidationError:
            context["error"] = "این نوبت دیگر قابل رزرو نیست. به زمان‌بندی برگردید و نوبت دیگری انتخاب کنید."
        else:
            context.update(
                quote=quote, wallet_amount=wallet_balance(request.user),
                form=CheckoutForm(initial={**draft, "slot_id": slot_id, "quote": quote["quote"], "key": uuid4().hex}),
                error="قیمت و مهلت دوباره بررسی شد. جزئیات فعلی را ببینید و دوباره تأیید کنید.",
            )
    return render(request, "venues/quote.html", context, status=status)


def verify_action(action, manager):
    if action not in (MANAGER_ACTIONS if manager else CUSTOMER_ACTIONS):
        raise Http404
    if action in PAYMENT_ACTIONS and not demo_enabled():
        raise Http404


@login_required
@never_cache
@require_POST
def booking_action(request, pk, action, manager=False):
    verify_action(action, manager)
    queryset = managed_reservations(request.user) if manager else Reservation.objects.filter(customer=request.user)
    booking = get_object_or_404(queryset.select_related("slot"), pk=pk)
    form = ActionForm(request.POST)
    if form.is_valid():
        try:
            updated = act(request.user, booking, action, manager=manager, **form.cleaned_data)
            record_feedback(request, updated, action, form.cleaned_data["attempt_id"])
        except ValidationError as error:
            messages.error(request, error.messages[0])
    else:
        messages.error(request, "اطلاعات اقدام معتبر نیست.")
    detail = "manager-reservation" if manager else "booking-detail"
    return redirect(detail, pk=pk)
