from django.contrib import admin

from .models import Amenity, Complex, ComplexImage, Facility, FacilityImage, SportType


class ComplexImageInline(admin.TabularInline):
    model = ComplexImage
    extra = 0


class FacilityImageInline(admin.TabularInline):
    model = FacilityImage
    extra = 0


@admin.register(Complex)
class ComplexAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "owner", "status", "active")
    list_filter = ("status", "active", "city")
    search_fields = ("name", "owner__username", "address")
    autocomplete_fields = ("owner",)
    inlines = (ComplexImageInline,)


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ("name", "complex", "capacity", "active")
    list_filter = ("active", "sports")
    search_fields = ("name", "complex__name")
    autocomplete_fields = ("complex",)
    filter_horizontal = ("sports", "amenities")
    inlines = (FacilityImageInline,)


admin.site.register([SportType, Amenity])
