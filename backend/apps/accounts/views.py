from django.contrib import messages
from django.contrib.auth import logout as session_logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import get_default_password_validators
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.bookings.cancellation import refund_amount, refund_percent
from apps.bookings.models import Reservation
from apps.bookings.services import expire_due, permitted_actions
from apps.bookings.payment_feedback import consume_feedback

from apps.payments.wallets import wallet_balance
from apps.reviews.services import eligible
from apps.venues.models import Complex, Facility

from .forms import AccountPasswordChangeForm, LoginForm, ProfileForm, RegistrationForm, register_customer
from .models import User
from .permissions import customer_reservation_details, is_customer, visible_reservations
from .roles import ROLE_SESSION_KEY, switchable_roles
from .services import RATE_LIMIT_MESSAGE, auth_retry_after


def rate_limit_response(request, retry):
    response = render(
        request, "accounts/rate_limited.html", {"message": RATE_LIMIT_MESSAGE},
        status=429,
    )
    response["Retry-After"] = str(retry)
    response["Cache-Control"] = "no-store"
    return response


@never_cache
def csrf_failure(request, reason=""):
    return render(request, "403_csrf.html", status=403)


class AccountLoginView(LoginView):
    authentication_form = LoginForm

    def post(self, request, *args, **kwargs):
        retry = auth_retry_after(request, "login")
        if retry:
            return rate_limit_response(request, retry)
        return super().post(request, *args, **kwargs)


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_variables()
def register(request):
    if request.user.is_authenticated:
        return redirect("profile")
    if request.method == "POST":
        retry = auth_retry_after(request, "register")
        if retry:
            return rate_limit_response(request, retry)
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid() and register_customer(form) is not None:
        messages.success(request, "حساب شما ساخته شد. اکنون وارد شوید.")
        return redirect("login")
    return render(request, "accounts/register.html", {
        "form": form, "password_rules": get_default_password_validators(),
    })


@never_cache
@require_POST
@sensitive_post_parameters()
@sensitive_variables()
def registration_password_checks(request):
    password = request.POST.get("password1", "")
    if not password or len(password) > 4096:
        return JsonResponse({"checks": []}, status=400)

    checks = []
    for validator in get_default_password_validators():
        try:
            validator.validate(password)
        except ValidationError:
            checks.append(False)
        else:
            checks.append(True)
    return JsonResponse({"checks": checks})


@login_required
@never_cache
@require_POST
def switch_role(request):
    selected = request.POST.get("role")
    if selected not in switchable_roles(request.user):
        raise PermissionDenied
    request.session[ROLE_SESSION_KEY] = selected
    origin = request.POST.get("next", "").strip()
    if origin.startswith("/") and url_has_allowed_host_and_scheme(origin, allowed_hosts=set()):
        return redirect(origin)
    return redirect("home")


@never_cache
@require_POST
def logout(request):
    session_logout(request)
    return redirect("home")


@login_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def profile(request):
    form = ProfileForm(request.POST if request.method == "POST" else None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "اطلاعات حساب ذخیره شد.")
        return redirect("profile")
    user = request.user
    now = timezone.now()
    upcoming = None
    if is_customer(user):
        upcoming = visible_reservations(user).filter(
            Q(state=Reservation.State.CONFIRMED, ends_at__gt=now)
            | Q(state=Reservation.State.HELD, hold_expires_at__gt=now),
        ).order_by("starts_at", "pk").first()
    return render(request, "accounts/profile.html", {
        "form": form,
        "display_name": user.get_full_name() or user.username,
        "profile_balance": wallet_balance(user),
        "upcoming": upcoming,
    })


@login_required
@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_variables()
def change_password(request):
    if request.method == "POST":
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=request.user.pk)
            form = AccountPasswordChangeForm(user, data=request.POST)
            if form.is_valid():
                form.save()
                update_session_auth_hash(request, user)
                messages.success(request, "گذرواژه تغییر کرد. برای استفاده از اپ دوباره وارد شوید.")
                return redirect("profile")
    else:
        form = AccountPasswordChangeForm(request.user)
    return render(request, "accounts/change_password.html", {"form": form})


@login_required
@never_cache
@require_safe
def my_bookings(request):
    if not is_customer(request.user):
        raise PermissionDenied
    reservations = visible_reservations(request.user).order_by("-created_at", "pk")
    expire_due(reservations)
    tabs = {
        "all": "همه", "upcoming": "پیش رو", "held": "در انتظار پرداخت",
        "past": "گذشته", "cancelled": "لغوشده", "expired": "منقضی‌شده",
    }
    selected = request.GET.get("status", "all")
    if selected not in tabs:
        selected = "all"
    now = timezone.now()
    filters = {
        "upcoming": Q(state=Reservation.State.CONFIRMED, ends_at__gt=now),
        "held": Q(state=Reservation.State.HELD),
        "past": Q(state__in=(Reservation.State.COMPLETED, Reservation.State.NO_SHOW))
                | Q(state=Reservation.State.CONFIRMED, ends_at__lte=now),
        "cancelled": Q(state=Reservation.State.CANCELLED),
        "expired": Q(state=Reservation.State.EXPIRED),
    }
    if selected in filters:
        reservations = reservations.filter(filters[selected])
    page = Paginator(reservations, 15).get_page(request.GET.get("page"))
    return render(request, "accounts/bookings.html", {"page": page, "tabs": tabs.items(), "selected": selected})


@login_required
@never_cache
@require_safe
def booking_detail(request, pk):
    if not is_customer(request.user):
        raise PermissionDenied
    expire_due(customer_reservation_details(request.user).filter(pk=pk))
    reservation = get_object_or_404(customer_reservation_details(request.user), pk=pk)
    support_phone = Complex.objects.filter(pk=reservation.complex_id_snapshot).values_list("phone", flat=True).first()
    public_facility = reservation.slot.facility_id if reservation.state == Reservation.State.EXPIRED and (
        Facility.objects.public().filter(pk=reservation.slot.facility_id).exists()
    ) else None
    now = timezone.now()
    actions = permitted_actions(reservation, now=now)
    refund_notice = ""
    if "cancel" in actions and reservation.state == Reservation.State.CONFIRMED:
        paid = reservation.amount if reservation.payment_method == Reservation.PaymentMethod.WALLET else sum(
            attempt.amount for attempt in reservation.visible_payments if attempt.state == "succeeded"
        )
        if paid:
            amount = refund_amount(paid, refund_percent(reservation, now))
            refund_notice = f"با لغو رزرو، نوبت آزاد می‌شود. مبلغ بازپرداخت در حال حاضر {amount:,} تومان است و به کیف پول واریز می‌شود."
    cancel_disabled = reservation.state == Reservation.State.CONFIRMED and "cancel" not in actions and now < reservation.starts_at
    cutoff_hours = reservation.cancellation_policy[-1]["hours"] if reservation.cancellation_policy else None
    wallet_refund = reservation.wallet_entries.filter(kind="refund").values_list("delta", flat=True).first()
    return render(request, "accounts/reservation.html", {"reservation": reservation, "support_phone": support_phone,
        "refund_notice": refund_notice, "wallet_refund": wallet_refund,
        "cancel_disabled": cancel_disabled, "cutoff_hours": cutoff_hours,
        "public_facility": public_facility,
        "actions": actions, "server_now": now, "can_review": eligible(reservation),
        "payment_feedback": consume_feedback(request, reservation)})
