from collections.abc import Mapping

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.api import TokenAccountMixin
from apps.accounts.permissions import customer_reservation_details, is_customer, managed_reservations
from apps.accounts.private_api import CustomerReservationSerializer, ManagedReservationSerializer

from .forms import ActionForm, CheckoutForm
from .services import BookingConflict, act, checkout, expire_due
from .views import verify_action


class Conflict(APIException):
    status_code = 409
    default_code = "booking_conflict"


def run_form(form, operation):
    if not form.is_valid():
        raise ValidationError({field: list(errors) for field, errors in form.errors.items()})
    try:
        return operation(**form.cleaned_data)
    except BookingConflict as error:
        raise Conflict(error.messages[0]) from error
    except DjangoValidationError as error:
        raise ValidationError({"non_field_errors": error.messages}) from error


def request_fields(request, allowed):
    if not isinstance(request.data, Mapping) or set(request.data) - set(allowed):
        raise ValidationError("فیلدهای درخواست معتبر نیستند.")
    return request.data


class CheckoutView(TokenAccountMixin, APIView):
    def get(self, request):
        if not is_customer(request.user):
            raise PermissionDenied
        key = request.query_params.get("key", "").strip()
        if not key or len(key) > 128:
            raise ValidationError({"key": ["شناسهٔ درخواست معتبر نیست."]})
        details = customer_reservation_details(request.user).filter(idempotency_key=key)
        expire_due(details)
        booking = get_object_or_404(details)
        return Response(CustomerReservationSerializer(booking).data)

    @sensitive_variables()
    def post(self, request):
        if not is_customer(request.user):
            raise PermissionDenied
        booking, created = run_form(CheckoutForm(request_fields(request, CheckoutForm.base_fields)), lambda **data: checkout(request.user, **data))
        detail = customer_reservation_details(request.user).get(pk=booking.pk)
        return Response(CustomerReservationSerializer(detail).data, status=201 if created else 200)


class ActionView(TokenAccountMixin, APIView):
    manager = False

    def post(self, request, pk, action):
        verify_action(action, self.manager)
        if not self.manager and not is_customer(request.user):
            raise PermissionDenied
        queryset = (managed_reservations(request.user) if self.manager else customer_reservation_details(request.user))
        booking = get_object_or_404(queryset.select_related("slot"), pk=pk)
        run_form(ActionForm(request_fields(request, ActionForm.base_fields)), lambda **data: act(request.user, booking, action, manager=self.manager, **data))
        booking = queryset.get(pk=pk)
        if self.manager:
            return Response(ManagedReservationSerializer(booking, context={"manager": True}).data)
        return Response(CustomerReservationSerializer(booking).data)
