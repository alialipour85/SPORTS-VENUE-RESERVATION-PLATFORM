from datetime import time, timedelta

from django import forms
from django.utils import timezone

from .planning import candidates, local_instant

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
CLOCK = forms.TimeInput(attrs={"type": "time"}, format="%H:%M")
MAX_PRICE = 2**63 - 1


class RangeForm(forms.Form):
    first = forms.DateField(label="از تاریخ", widget=DATE)
    last = forms.DateField(label="تا تاریخ", widget=DATE)

    def clean(self):
        data = super().clean()
        first, last = data.get("first"), data.get("last")
        today = timezone.localdate()
        if first and last and (first < today or last < first or (last-first).days >= 31
                               or last > today + timedelta(days=180)):
            raise forms.ValidationError("حداکثر ۳۱ روز از امروز تا ۱۸۰ روز آینده انتخاب کنید.")
        return data


class RuleForm(RangeForm):
    weekday = forms.TypedChoiceField(label="روز هفته", coerce=int, choices=enumerate(
        ("دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه")))
    opens = forms.TimeField(label="ساعت باز شدن", widget=CLOCK)
    closes = forms.TimeField(label="ساعت بسته شدن", widget=CLOCK)
    duration = forms.IntegerField(label="مدت (دقیقه)", min_value=15, max_value=720)
    gap = forms.IntegerField(label="فاصله (دقیقه)", min_value=0, max_value=720, required=False)
    price = forms.IntegerField(label="قیمت (تومان)", min_value=0, max_value=MAX_PRICE)

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        if data["opens"] >= data["closes"]:
            raise forms.ValidationError("برنامهٔ شبانه را به دو قانون روزانه تقسیم کنید.")
        data["gap"] = data["gap"] or 0
        data["intervals"] = candidates(data)
        if not data["intervals"]:
            raise forms.ValidationError("هیچ بازهٔ کاملی در محدودهٔ انتخابی وجود ندارد.")
        return data


class IntervalForm(forms.Form):
    date = forms.DateField(label="تاریخ", widget=DATE)
    opens = forms.TimeField(label="شروع", widget=CLOCK)
    closes = forms.TimeField(label="پایان", widget=CLOCK)

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        day = data["date"]
        today = timezone.localdate()
        if not today <= day <= today + timedelta(days=180):
            raise forms.ValidationError("تاریخ باید در ۱۸۰ روز آینده باشد.")
        if data["opens"] >= data["closes"]:
            raise forms.ValidationError("ساعت پایان باید بعد از شروع و در همان روز باشد.")
        data["intervals"] = [(local_instant(day, data["opens"]), local_instant(day, data["closes"]))]
        return data


class SlotForm(IntervalForm):
    price = forms.IntegerField(label="قیمت (تومان)", min_value=0, max_value=MAX_PRICE)


class ClosureForm(IntervalForm):
    all_day = forms.BooleanField(label="تعطیلی تمام روز", required=False)
    opens = forms.TimeField(label="شروع", widget=CLOCK, required=False)
    closes = forms.TimeField(label="پایان", widget=CLOCK, required=False)
    reason = forms.CharField(label="علت", max_length=250)

    def clean(self):
        data = self.cleaned_data
        if data.get("all_day") and data.get("date") and not self.errors:
            day = data["date"]
            data.update(opens=time.min, closes=time.max)
            super().clean()
            data["intervals"] = [(local_instant(day, time.min), local_instant(day + timedelta(days=1), time.min))]
            return data
        if not data.get("opens") or not data.get("closes"):
            raise forms.ValidationError("ساعت شروع و پایان را مشخص کنید یا تعطیلی تمام روز را انتخاب کنید.")
        return super().clean()


class PriceForm(forms.Form):
    price = forms.IntegerField(label="قیمت (تومان)", min_value=0, max_value=MAX_PRICE)
    disable = forms.BooleanField(label="بازه غیرفعال شود", required=False)
