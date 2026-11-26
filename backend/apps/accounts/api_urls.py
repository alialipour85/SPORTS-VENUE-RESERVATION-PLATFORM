from django.urls import path

from . import api, private_api

urlpatterns = [
    path("auth/register/", api.RegisterView.as_view(), name="api-register"),
    path("auth/login/", api.LoginView.as_view(), name="api-login"),
    path("auth/logout/", api.LogoutView.as_view(), name="api-logout"),
    path("me/", api.MeView.as_view(), name="api-me"),
    path("me/change-password/", api.ChangePasswordView.as_view(), name="api-change-password"),
    path("me/reservations/", private_api.CustomerReservationList.as_view(), name="api-my-reservations"),
    path("me/reservations/<uuid:pk>/", private_api.CustomerReservationDetail.as_view(), name="api-my-reservation"),
    path("manager/complexes/", private_api.ManagedComplexList.as_view(), name="api-manager-complexes"),
    path("manager/complexes/<uuid:pk>/", private_api.ManagedComplexDetail.as_view(), name="api-manager-complex"),
    path("manager/complexes/<uuid:complex_pk>/facilities/<uuid:pk>/",
         private_api.ManagedFacilityDetail.as_view(), name="api-manager-facility"),
    path("manager/reservations/", private_api.ManagedReservationList.as_view(), name="api-manager-reservations"),
    path("manager/reservations/<uuid:pk>/", private_api.ManagedReservationDetail.as_view(), name="api-manager-reservation"),
]
