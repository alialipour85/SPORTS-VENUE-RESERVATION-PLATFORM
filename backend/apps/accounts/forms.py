from django import forms
from django.conf import settings
from django.contrib.auth.forms import (
    AdminPasswordChangeForm, AuthenticationForm, PasswordChangeForm, UserCreationForm,
)
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.views.decorators.debug import sensitive_variables

from .models import User
from .authentication import is_demo_username
from .services import revoke_mobile_token

INVALID_LOGIN = "نام کاربری یا گذرواژه درست نیست."
USERNAME_TAKEN = "این نام کاربری قبلاً ثبت شده است."
PASSWORD_MISMATCH = "گذرواژه و تکرار آن یکسان نیستند."
PROFILE_FIELDS = ("first_name", "last_name", "phone", "email")
PROFILE_LABELS = {
    "first_name": "نام", "last_name": "نام خانوادگی", "phone": "شمارهٔ تماس", "email": "ایمیل (اختیاری)",
}


class RegistrationForm(UserCreationForm):
    error_messages = {**UserCreationForm.error_messages, "password_mismatch": PASSWORD_MISMATCH}

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", *PROFILE_FIELDS)
        labels = {**PROFILE_LABELS, "username": "نام کاربری"}
        error_messages = {"username": {"unique": USERNAME_TAKEN}}

    def clean_username(self):
        username = self.cleaned_data["username"]
        if is_demo_username(username):
            raise ValidationError("این نام کاربری برای حساب نمونه رزرو شده است.", code="reserved")
        return super().clean_username()

    @sensitive_variables()
    def save(self, commit=True):
        self.instance.role = User.Role.CUSTOMER
        self.instance.is_staff = False
        self.instance.is_superuser = False
        return super().save(commit=commit)


@sensitive_variables()
def register_customer(form):
    try:
        with transaction.atomic():
            return form.save()
    except IntegrityError:
        # A concurrent registration may claim the username after form validation.
        if User.objects.filter(username=form.instance.username).exists():
            form.add_error("username", ValidationError(USERNAME_TAKEN, code="unique"))
            return None
        raise


class LoginForm(AuthenticationForm):
    error_messages = {"invalid_login": INVALID_LOGIN, "inactive": INVALID_LOGIN}

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not settings.DEBUG and is_demo_username(user.username):
            raise self.get_invalid_login_error()


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = PROFILE_FIELDS
        labels = PROFILE_LABELS

    @sensitive_variables()
    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            user.save(update_fields=self.changed_data)
        return user


class AccountPasswordChangeForm(PasswordChangeForm):
    error_messages = {
        **PasswordChangeForm.error_messages,
        "password_incorrect": "گذرواژهٔ فعلی درست نیست.",
        "password_mismatch": PASSWORD_MISMATCH,
    }

    @sensitive_variables()
    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            user.save(update_fields=["password"])
            revoke_mobile_token(user)
        return user


class RevokingAdminPasswordChangeForm(AdminPasswordChangeForm):
    @transaction.atomic
    @sensitive_variables()
    def save(self, commit=True):
        if commit:
            self.user = User.objects.select_for_update().get(pk=self.user.pk)
        user = super().save(commit=commit)
        if commit:
            revoke_mobile_token(user)
        return user
