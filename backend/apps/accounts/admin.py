from uuid import uuid4

from django.contrib import admin, messages
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.decorators import method_decorator
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods

from apps.core.persian_dates import PersianSplitDateTimeField
from apps.payments.wallet_views import WalletAdjustmentForm, wallet_entries
from apps.payments.wallets import adjust_wallet, can_adjust_wallet, wallet_balance
from rest_framework.authtoken.models import TokenProxy

from .forms import RevokingAdminPasswordChangeForm
from .models import User
from .roles import sync_role_group


@admin.register(User)
class PlatformUserAdmin(UserAdmin):
    formfield_overrides = {models.DateTimeField: {"form_class": PersianSplitDateTimeField, "widget": PersianSplitDateTimeField.widget}}
    change_password_form = RevokingAdminPasswordChangeForm
    list_display = (*UserAdmin.list_display, "role")
    list_filter = (*UserAdmin.list_filter, "role")
    fieldsets = (*UserAdmin.fieldsets, ("ورزش‌یار", {"fields": ("role", "phone")}))
    add_fieldsets = (*UserAdmin.add_fieldsets, ("ورزش‌یار", {"fields": ("role", "phone")}))

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        if obj and can_adjust_wallet(request.user):
            return (*fieldsets, ("کیف پول", {"fields": ("wallet_summary",)}))
        return fieldsets

    readonly_fields = ("wallet_summary",)

    @admin.display(description="موجودی و اصلاح کیف پول")
    def wallet_summary(self, obj):
        url = reverse("admin:adjust-wallet", args=[obj.pk])
        return format_html('<bdi>{}</bdi> تومان · <a href="{}">شارژ، کاهش و گردش کیف پول</a>', f"{wallet_balance(obj):,}", url)

    def get_urls(self):
        return [path("<int:pk>/wallet/", self.admin_site.admin_view(self.wallet_view),
                     name="adjust-wallet")] + super().get_urls()

    @method_decorator(require_http_methods(["GET", "POST"]))
    def wallet_view(self, request, pk):
        if not can_adjust_wallet(request.user) or not self.has_view_permission(request):
            raise PermissionDenied
        account = get_object_or_404(User, pk=pk)
        form = WalletAdjustmentForm(request.POST if request.method == "POST" else None, initial={"key": uuid4()})
        if form.is_valid():
            try:
                adjust_wallet(request.user, account, **form.cleaned_data)
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(request, "اصلاح موجودی و دلیل آن ثبت شد.")
                return redirect("admin:adjust-wallet", pk)
        return render(request, "accounts/wallet_adjust.html", {
            "account": account, "form": form, "balance": wallet_balance(account), "page": wallet_entries(request, account),
        })

    def has_add_permission(self, request):
        return request.user.is_superuser and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(request, obj)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        sync_role_group(form.instance)


admin.site.unregister(Group)
admin.site.unregister(TokenProxy)


@admin.register(Group)
class PlatformGroupAdmin(GroupAdmin):
    def has_add_permission(self, request):
        return request.user.is_superuser and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(request, obj)
