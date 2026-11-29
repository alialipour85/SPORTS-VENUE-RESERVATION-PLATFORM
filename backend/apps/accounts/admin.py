from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.db import models

from apps.core.persian_dates import PersianSplitDateTimeField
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
