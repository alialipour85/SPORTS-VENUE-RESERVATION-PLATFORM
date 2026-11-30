from functools import wraps

from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import PermissionDenied
from django.urls import path
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect

from apps.accounts.forms import INVALID_LOGIN
from apps.accounts.models import User
from apps.accounts.permissions import is_platform_administrator
from apps.accounts.services import auth_retry_after
from apps.accounts.views import rate_limit_response
from apps.bookings.reports import report
from apps.venues.models import Complex


class PlatformAdminAuthenticationForm(AdminAuthenticationForm):
    error_messages = {**AdminAuthenticationForm.error_messages, "invalid_login": INVALID_LOGIN}

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.role != User.Role.ADMINISTRATOR:
            raise self.get_invalid_login_error()


class PlatformAdminSite(AdminSite):
    login_form = PlatformAdminAuthenticationForm

    def has_permission(self, request):
        return is_platform_administrator(request.user)

    def admin_view(self, view, cacheable=False):
        protected = super().admin_view(view, cacheable=cacheable)

        @wraps(protected)
        def scoped(request, *args, **kwargs):
            user = request.user
            if getattr(user, "website_role", None) and user.role == User.Role.ADMINISTRATOR and not self.has_permission(request):
                raise PermissionDenied
            return protected(request, *args, **kwargs)

        return scoped

    def get_urls(self):
        return [path("reports/", self.admin_view(self.report_view), name="platform-report")] + super().get_urls()

    def report_view(self, request):
        return report(request, platform=True)

    def index(self, request, extra_context=None):
        context = dict(extra_context or {})
        if self._registry[Complex].has_view_or_change_permission(request):
            context["pending_complexes"] = Complex.objects.filter(status=Complex.Status.PENDING).count()
        return super().index(request, context)

    @method_decorator(csrf_protect)
    def login(self, request, extra_context=None):
        if request.method == "POST":
            retry = auth_retry_after(request, "login")
            if retry:
                return rate_limit_response(request, retry)
        return super().login(request, extra_context)
