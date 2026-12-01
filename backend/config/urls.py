from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path
from rest_framework.routers import SimpleRouter
from django.views.static import serve

from apps.accounts import views as accounts
from apps.accounts import manager
from apps.bookings import api as booking_api, reports, views as bookings
from apps.core.health import health
from apps.payments import wallet_views
from apps.reviews import api as review_api, views as reviews
from apps.schedules import api as schedules_api, views as schedules
from apps.venues import onboarding, views as venues
from apps.venues.api import ComplexViewSet, FacilityViewSet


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
    path("accounts/role/", accounts.switch_role, name="switch-role"),
    path("accounts/logout/", accounts.logout, name="logout"),
    path("accounts/register/", accounts.register, name="register"),
    path("accounts/register/password-checks/", accounts.registration_password_checks, name="registration-password-checks"),
    path("accounts/wallet/", wallet_views.wallet, name="wallet"),
    path("accounts/profile/", accounts.profile, name="profile"),
    path("accounts/password/change/", accounts.change_password, name="change-password"),
    path("bookings/<uuid:pk>/review/", reviews.customer_review, name="booking-review"),
    path("bookings/<uuid:pk>/review/withdraw/", reviews.withdraw_review, name="booking-review-withdraw"),
    path("manager/reservations/<uuid:pk>/review/", reviews.reply, name="manager-review-reply"),
    path("api/v1/me/reservations/<uuid:pk>/review/", review_api.CustomerReviewView.as_view(), name="api-booking-review"),
    path("api/v1/complexes/<uuid:pk>/reviews/", review_api.PublicReviewList.as_view(), name="api-complex-reviews"),
    path("bookings/confirm/", bookings.confirm, name="booking-confirm"),
    path("bookings/<uuid:pk>/<slug:action>/", bookings.booking_action, name="booking-action"),
    path("manager/reservations/<uuid:pk>/<slug:action>/", bookings.booking_action, {"manager": True}, name="manager-booking-action"),
    path("api/v1/bookings/", booking_api.CheckoutView.as_view(), name="api-checkout"),
    path("api/v1/me/reservations/<uuid:pk>/<slug:action>/", booking_api.ActionView.as_view(), name="api-booking-action"),
    path("api/v1/manager/reservations/<uuid:pk>/<slug:action>/", booking_api.ActionView.as_view(manager=True), name="api-manager-booking-action"),
    path("bookings/", accounts.my_bookings, name="my-bookings"),
    path("bookings/<uuid:pk>/", accounts.booking_detail, name="booking-detail"),
    path("manager/complexes/<uuid:complex_pk>/facilities/<uuid:pk>/schedule/", schedules.schedule, name="facility-schedule"),
    path("manager/complexes/<uuid:complex_pk>/facilities/<uuid:pk>/schedule/<int:slot_pk>/", schedules.slot_edit, name="facility-slot-edit"),
    path("api/v1/facilities/<uuid:pk>/slots/", schedules_api.SlotsView.as_view(), name="facility-slots"),
    path("api/v1/facilities/<uuid:pk>/slots/<int:slot_pk>/quote/", schedules_api.QuoteView.as_view(), name="facility-quote"),
    path("manager/reports/", reports.report, name="manager-report"),
    path("manager/complexes/<uuid:pk>/edit/", onboarding.edit_complex, name="manager-complex-edit"),
    path("manager/", manager.dashboard, name="manager-dashboard"),
    path("manager/complexes/<uuid:pk>/", manager.complex_detail, name="manager-complex"),
    path("manager/complexes/<uuid:complex_pk>/facilities/<uuid:pk>/", manager.facility_detail, name="manager-facility"),
    path("manager/reservations/<uuid:pk>/", manager.reservation_detail, name="manager-reservation"),
    path("health/", health, name="health"),
    path("api/v1/", include(router.urls)),
    path("api/v1/", include("apps.accounts.api_urls")),
    re_path(r"^api/v1/.*$", api_not_found),
    path("admin/", admin.site.urls),
    re_path(
    r"^media/(?P<path>.*)$",
    serve,
    {"document_root": settings.MEDIA_ROOT},
),
]

admin.site.site_header = "مدیریت ورزش‌یار"
admin.site.site_title = "ورزش‌یار"
admin.site.index_title = "مدیریت سامانه"

urlpatterns += static(
    settings.MEDIA_URL,
    document_root=settings.MEDIA_ROOT
)
