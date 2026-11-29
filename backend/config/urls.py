from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path
from django.views.decorators.http import require_safe
from rest_framework.routers import SimpleRouter

from apps.accounts import views as accounts
from apps.accounts import manager
from apps.schedules import api as schedules_api, views as schedules
from apps.venues import onboarding, views as venues
from apps.venues.api import ComplexViewSet, FacilityViewSet


@require_safe
def health(request):
    return JsonResponse({"status": "ok"})


def api_not_found(request):
    return JsonResponse({"code": "not_found", "message": "مورد موردنظر پیدا نشد.", "fields": {}}, status=404)


router = SimpleRouter()
router.register("complexes", ComplexViewSet, basename="api-complex")
router.register("facilities", FacilityViewSet, basename="api-facility")

urlpatterns = [
    path("", venues.home, name="home"),
    path("complexes/apply/", onboarding.apply, name="complex-apply"),
    path("manager/complexes/<uuid:complex_pk>/facilities/new/", onboarding.facility_form, name="facility-create"),
    path("manager/complexes/<uuid:complex_pk>/facilities/<uuid:pk>/edit/", onboarding.facility_form, name="facility-edit"),
    path("complexes/", venues.directory, name="directory"),
    path("complexes/<uuid:pk>/", venues.complex_detail, name="complex-detail"),
    path("facilities/<uuid:pk>/slots/<int:slot_pk>/quote/", schedules.web_quote, name="web-slot-quote"),
    path("facilities/<uuid:pk>/", venues.facility_detail, name="facility-detail"),
    path("accounts/login/", accounts.AccountLoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("accounts/logout/", accounts.logout, name="logout"),
    path("accounts/register/", accounts.register, name="register"),
    path("accounts/profile/", accounts.profile, name="profile"),
    path("accounts/password/change/", accounts.change_password, name="change-password"),
    path("bookings/", accounts.my_bookings, name="my-bookings"),
    path("bookings/<uuid:pk>/", accounts.booking_detail, name="booking-detail"),
    path("manager/complexes/<uuid:complex_pk>/facilities/<uuid:pk>/schedule/", schedules.schedule, name="facility-schedule"),
    path("manager/complexes/<uuid:complex_pk>/facilities/<uuid:pk>/schedule/<int:slot_pk>/", schedules.slot_edit, name="facility-slot-edit"),
    path("api/v1/facilities/<uuid:pk>/slots/", schedules_api.SlotsView.as_view(), name="facility-slots"),
    path("api/v1/facilities/<uuid:pk>/slots/<int:slot_pk>/quote/", schedules_api.QuoteView.as_view(), name="facility-quote"),
    path("manager/", manager.dashboard, name="manager-dashboard"),
    path("manager/complexes/<uuid:pk>/", manager.complex_detail, name="manager-complex"),
    path("manager/complexes/<uuid:complex_pk>/facilities/<uuid:pk>/", manager.facility_detail, name="manager-facility"),
    path("manager/reservations/<uuid:pk>/", manager.reservation_detail, name="manager-reservation"),
    path("health/", health, name="health"),
    path("api/v1/", include(router.urls)),
    path("api/v1/", include("apps.accounts.api_urls")),
    re_path(r"^api/v1/.*$", api_not_found),
    path("admin/", admin.site.urls),
]

admin.site.site_header = "مدیریت ورزش‌یار"
admin.site.site_title = "ورزش‌یار"
admin.site.index_title = "مدیریت سامانه"

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
