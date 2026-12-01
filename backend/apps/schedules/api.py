from django.core.exceptions import ValidationError as DjangoValidationError
from django.forms import DateField
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.api import TokenAccountMixin
from apps.accounts.permissions import is_customer
from apps.bookings.services import demo_enabled
from apps.payments.wallets import wallet_balance
from apps.venues.models import Facility

from .availability import issue_quote, slot_cards
from .forms import RangeForm


class ApiRangeForm(RangeForm):
    first = DateField(input_formats=["%Y-%m-%d"])
    last = DateField(input_formats=["%Y-%m-%d"])


class SlotsView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    def get(self, request, pk):
        facility = get_object_or_404(Facility.objects.public(), pk=pk)
        now = timezone.now()
        today = timezone.localtime(now).date().isoformat()
        first = request.query_params.get("first", today)
        form = ApiRangeForm({"first": first, "last": request.query_params.get("last", first)})
        if not form.is_valid():
            raise ValidationError(form.errors.get_json_data())
        return Response({"server_time": now, "timezone": "Asia/Tehran", "results": list(
            slot_cards(facility, form.cleaned_data["first"], form.cleaned_data["last"], now)
        )}, headers={"Cache-Control": "no-store"})


class QuoteView(TokenAccountMixin, APIView):
    def post(self, request, pk, slot_pk):
        if not is_customer(request.user):
            raise PermissionDenied
        facility = get_object_or_404(Facility.objects.public(), pk=pk)
        try:
            quote = issue_quote(request.user, facility, slot_pk)
            quote["payment_methods"] = ["at_venue", "wallet"]
            quote["wallet_balance"] = wallet_balance(request.user)
            if demo_enabled():
                quote["payment_methods"].append("demo")
            return Response(quote, headers={"Cache-Control": "no-store"})
        except DjangoValidationError as error:
            raise ValidationError({"slot": error.messages}) from error
