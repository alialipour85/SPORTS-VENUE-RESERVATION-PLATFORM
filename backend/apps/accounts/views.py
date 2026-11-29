from django.contrib import messages
from django.contrib.auth import logout as session_logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.venues.models import Complex

from .forms import AccountPasswordChangeForm, LoginForm, ProfileForm, RegistrationForm, register_customer
from .models import User
from .permissions import customer_reservation_details, is_customer, visible_reservations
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
    return render(request, "accounts/register.html", {"form": form})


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
    return render(request, "accounts/profile.html", {"form": form})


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
    page = Paginator(reservations, 15).get_page(request.GET.get("page"))
    return render(request, "accounts/bookings.html", {"page": page})


@login_required
@never_cache
@require_safe
def booking_detail(request, pk):
    if not is_customer(request.user):
        raise PermissionDenied
    reservation = get_object_or_404(customer_reservation_details(request.user), pk=pk)
    support_phone = Complex.objects.filter(pk=reservation.complex_id_snapshot).values_list("phone", flat=True).first()
    return render(request, "accounts/reservation.html", {"reservation": reservation, "support_phone": support_phone})
