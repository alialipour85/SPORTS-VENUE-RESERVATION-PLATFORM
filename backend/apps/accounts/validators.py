from django.contrib.auth.password_validation import MinimumLengthValidator
from django.core.exceptions import ValidationError


class PersianMinimumLengthValidator(MinimumLengthValidator):
    def validate(self, password, user=None):
        try:
            super().validate(password, user)
        except ValidationError as error:
            raise ValidationError(
                "این رمز عبور خیلی کوتاه است. دست‌کم %(min_length)d نویسه وارد کنید.",
                code=error.code, params=error.params,
            ) from None

    def get_help_text(self):
        return f"گذرواژه باید دست‌کم {self.min_length} نویسه داشته باشد."
