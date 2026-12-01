from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html

from .forms import clean_photo
from .onboarding import moderate


class InlinePhotoForm(forms.ModelForm):
    def clean_image(self):
        image = self.cleaned_data["image"]
        if "image" in self.changed_data and image:
            return clean_photo(image)
        return image


class ModerationForm(forms.Form):
    status = forms.ChoiceField(label="تصمیم", choices=[
        ("approved", "تأیید یا فعال‌سازی مجدد"), ("rejected", "رد"), ("suspended", "تعلیق"),
    ])
    reason = forms.CharField(label="دلیل تصمیم", widget=forms.Textarea, required=False, max_length=2000)


from .models import Amenity, Complex, ComplexImage, Facility, FacilityImage, SportType


class ComplexImageInline(admin.TabularInline):
    model = ComplexImage
    form = InlinePhotoForm
    extra = 0


class FacilityImageInline(admin.TabularInline):
    model = FacilityImage
    form = InlinePhotoForm
    extra = 0


@admin.register(Complex)
class ComplexAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "owner", "status", "active")
    list_filter = ("status", "active", "city")
    search_fields = ("name", "owner__username", "address")
    readonly_fields = ("owner", "status", "active", "moderation_reason", "moderation_link")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        editable = {"name", "city", "area", "address", "phone", "description", "rules"}
        obj.save(update_fields=editable.intersection(form.changed_data))

    @admin.display(description="بررسی درخواست")
    def moderation_link(self, obj):
        return format_html('<a href="{}">ثبت تصمیم</a>', reverse("admin:venue-moderate", args=[obj.pk]))

    def get_urls(self):
        return [path("<uuid:pk>/moderate/", self.admin_site.admin_view(self.moderation_view),
                     name="venue-moderate")] + super().get_urls()

    def moderation_view(self, request, pk):
        if not self.has_change_permission(request):
            raise PermissionDenied
        venue = get_object_or_404(Complex, pk=pk)
        if venue.owner_id == request.user.pk and not request.user.is_superuser:
            return render(request, "venues/form.html", {
                "title": f"بررسی {venue.name}",
                "blocked_reason": "این درخواست متعلق به حساب خودت است. بررسی و تأیید آن باید توسط مدیر سامانهٔ دیگری انجام شود.",
            }, status=403)
        form = ModerationForm(request.POST if request.method == "POST" else None)
        if form.is_valid():
            try:
                moderate(request.user, pk, **form.cleaned_data)
            except ValueError as error:
                form.add_error(None, str(error))
            else:
                return redirect("admin:venues_complex_change", pk)
        return render(request, "venues/form.html", {"form": form, "title": f"بررسی {venue.name}"})

    inlines = (ComplexImageInline,)


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    def get_readonly_fields(self, request, obj=None):
        return ("complex",) if obj else ()

    list_display = ("name", "complex", "capacity", "active")
    list_filter = ("active", "sports")
    search_fields = ("name", "complex__name")
    autocomplete_fields = ("complex",)
    def has_delete_permission(self, request, obj=None):
        return False

    filter_horizontal = ("sports", "amenities")
    inlines = (FacilityImageInline,)


admin.site.register([SportType, Amenity])
