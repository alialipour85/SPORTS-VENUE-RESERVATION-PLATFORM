from django import forms

from .models import Reservation
from .services import demo_enabled


class CheckoutForm(forms.Form):
    slot_id = forms.IntegerField(min_value=1, max_value=2**63-1, widget=forms.HiddenInput)
    quote = forms.CharField(max_length=2048, widget=forms.HiddenInput)
    key = forms.CharField(max_length=128, widget=forms.HiddenInput)
    method = forms.ChoiceField(label="روش پرداخت")
    notes = forms.CharField(label="یادداشت رزرو (اختیاری)", max_length=250, required=False,
                            widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["method"].choices = [
            choice for choice in Reservation.PaymentMethod.choices
            if choice[0] != Reservation.PaymentMethod.DEMO or demo_enabled()
        ]


class ActionForm(forms.Form):
    reason = forms.CharField(max_length=250, required=False)
    attempt_id = forms.UUIDField(required=False)
