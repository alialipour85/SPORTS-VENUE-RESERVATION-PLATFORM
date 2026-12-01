from collections.abc import Mapping

from django.db import transaction
from django.views.decorators.debug import sensitive_variables
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, AuthenticationFailed, Throttled
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.payments.wallets import wallet_balance

from .authentication import MobileTokenAuthentication, require_secure_mobile_request
from .forms import (
    INVALID_LOGIN, PROFILE_FIELDS, AccountPasswordChangeForm, LoginForm, ProfileForm,
    RegistrationForm, register_customer,
)
from .models import User
from .services import auth_retry_after, issue_mobile_token, revoke_mobile_token, token_is_current

REGISTER_ALIASES = {"password": "password1", "password_confirm": "password2"}
CHANGE_PASSWORD_ALIASES = {
    "old_password": "old_password", "new_password": "new_password1",
    "new_password_confirm": "new_password2",
}


class AccountSerializer(serializers.ModelSerializer):
    wallet_balance = serializers.SerializerMethodField()

    def get_wallet_balance(self, user):
        return wallet_balance(user)

    class Meta:
        model = User
        fields = ("id", "username", "role", *PROFILE_FIELDS, "wallet_balance")
        read_only_fields = fields


class InvalidCredentials(APIException):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_code = "invalid_credentials"
    default_detail = INVALID_LOGIN
    auth_header = "Token"


@sensitive_variables()
def form_data(request, fields, aliases=None):
    allowed = {*fields, *(aliases or {})}
    payload = request.data
    if not isinstance(payload, Mapping):
        raise serializers.ValidationError({"non_field_errors": ["یک شیء JSON بفرستید."]})
    errors = {}
    for field, value in payload.items():
        if field not in allowed:
            errors[field] = ["این فیلد پذیرفته نمی‌شود."]
        elif not isinstance(value, str):
            errors[field] = ["مقدار این فیلد باید متنی باشد."]
    if errors:
        raise serializers.ValidationError(errors)
    return {(aliases or {}).get(field, field): value for field, value in payload.items()}


@sensitive_variables()
def invalid_form(form, aliases=None):
    public_names = {value: key for key, value in (aliases or {}).items()}
    raise serializers.ValidationError({
        public_names.get(field, field if field != "__all__" else "non_field_errors"): list(errors)
        for field, errors in form.errors.items()
    })


class PrivateResponseMixin:
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response


class PublicAccountAction(PrivateResponseMixin, APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    parser_classes = (JSONParser,)
    action = None

    def initial(self, request, *args, **kwargs):
        require_secure_mobile_request(request)
        super().initial(request, *args, **kwargs)
        if request.method == "POST":
            retry = auth_retry_after(request, self.action)
            if retry:
                raise Throttled(wait=retry)


class RegisterView(PublicAccountAction):
    action = "register"

    @sensitive_variables()
    def post(self, request):
        data = form_data(request, ("username", *PROFILE_FIELDS), REGISTER_ALIASES)
        form = RegistrationForm(data=data)
        if not form.is_valid():
            invalid_form(form, REGISTER_ALIASES)
        user = register_customer(form)
        if user is None:
            invalid_form(form, REGISTER_ALIASES)
        return Response(AccountSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(PublicAccountAction):
    action = "login"

    @sensitive_variables()
    def post(self, request):
        data = form_data(request, ("username", "password"))
        form = LoginForm(request=request, data=data)
        if not form.is_valid():
            if form.non_field_errors():
                raise InvalidCredentials
            invalid_form(form)
        user = form.get_user()
        token = issue_mobile_token(user)
        if token is None:
            raise InvalidCredentials
        return Response({"token": token.key, "user": AccountSerializer(user).data})


class TokenAccountMixin(PrivateResponseMixin):
    authentication_classes = (MobileTokenAuthentication,)
    permission_classes = (IsAuthenticated,)
    parser_classes = (JSONParser,)


class LogoutView(TokenAccountMixin, APIView):
    @sensitive_variables()
    def post(self, request):
        revoke_mobile_token(request.user, request.auth)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(TokenAccountMixin, APIView):
    def get(self, request):
        return Response(AccountSerializer(request.user).data)

    @transaction.atomic
    @sensitive_variables()
    def patch(self, request):
        data = form_data(request, PROFILE_FIELDS)
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if not token_is_current(user, request.auth):
            raise AuthenticationFailed
        values = {field: getattr(user, field) for field in PROFILE_FIELDS}
        values.update(data)
        form = ProfileForm(data=values, instance=user)
        if not form.is_valid():
            invalid_form(form)
        return Response(AccountSerializer(form.save()).data)


class ChangePasswordView(TokenAccountMixin, APIView):
    @transaction.atomic
    @sensitive_variables()
    def post(self, request):
        data = form_data(request, (), CHANGE_PASSWORD_ALIASES)
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if not token_is_current(user, request.auth):
            raise AuthenticationFailed
        form = AccountPasswordChangeForm(user, data=data)
        if not form.is_valid():
            invalid_form(form, CHANGE_PASSWORD_ALIASES)
        form.save()
        return Response(status=status.HTTP_204_NO_CONTENT)
