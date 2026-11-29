import re
from datetime import date, datetime

import jdatetime
from django import forms
from django.contrib.admin.widgets import AdminSplitDateTime
from django.core.exceptions import ValidationError
from django.utils import timezone

MONTHS = ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
          "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")
WEEKDAYS = ("دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه")
PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
ASCII_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def persian_date(value, style="datetime"):
    if not isinstance(value, date):
        return ""
    if isinstance(value, datetime) and timezone.is_aware(value):
        value = timezone.localtime(value)
    day = jdatetime.date.fromgregorian(date=value)
    if style == "input":
        return f"{day.year:04}/{day.month:02}/{day.day:02}".translate(PERSIAN_DIGITS)
    label = f"{WEEKDAYS[value.weekday()]} {day.day} {MONTHS[day.month - 1]}"
    if style != "day":
        label += f" {day.year}"
    if style == "datetime" and isinstance(value, datetime):
        label += f"، {value:%H:%M}"
    return label.translate(PERSIAN_DIGITS)


class PersianDateWidget(forms.TextInput):
    def __init__(self, attrs=None):
        super().__init__({"inputmode": "numeric", "dir": "ltr", "placeholder": "۱۴۰۵/۰۸/۰۸", **(attrs or {})})

    def format_value(self, value):
        return persian_date(value, "input") if isinstance(value, date) else super().format_value(value)


class PersianDateField(forms.DateField):
    widget = PersianDateWidget

    def to_python(self, value):
        if isinstance(value, str):
            normalized = value.strip().translate(ASCII_DIGITS)
            if re.fullmatch(r"[0-9]{4}/[0-9]{1,2}/[0-9]{1,2}", normalized):
                try:
                    return jdatetime.date(*map(int, normalized.split("/"))).togregorian()
                except (ValueError, OverflowError):
                    pass
            elif re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", normalized):
                return super().to_python(normalized)
            if normalized:
                raise ValidationError("تاریخ شمسی را به صورت ۱۴۰۵/۰۸/۰۸ وارد کنید.", code="invalid")
        return super().to_python(value)


class PersianSplitDateTimeWidget(AdminSplitDateTime):
    def __init__(self, attrs=None):
        super().__init__(attrs)
        self.widgets[0] = PersianDateWidget(attrs)


class PersianSplitDateTimeField(forms.SplitDateTimeField):
    widget = PersianSplitDateTimeWidget

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.fields = (PersianDateField(), self.fields[1])
